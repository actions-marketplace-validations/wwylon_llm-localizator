<?php
/**
 * Translating posts and pages: send a post's texts to the local server as source strings (namespace "wp-posts"),
 * and after translating there, create or refresh a draft copy in the target language. The original post is never
 * changed and nothing is published.
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

const LLM_LOCALIZATOR_POSTS_NS = 'wp-posts';

/** Calls $visit on the HTML of every block that has no inner blocks; $visit returns the new HTML. */
function llm_localizator_walk_blocks( array $blocks, callable $visit, array &$counter ) {
	foreach ( $blocks as &$block ) {
		if ( ! empty( $block['innerBlocks'] ) ) {
			$block['innerBlocks'] = llm_localizator_walk_blocks( $block['innerBlocks'], $visit, $counter );
			continue;
		}
		$html = (string) $block['innerHTML'];
		// Code stays as written; blocks without any letters hold nothing to translate.
		if ( in_array( $block['blockName'], array( 'core/code', 'core/preformatted', 'core/html', 'core/shortcode' ), true )
			|| ! preg_match( '/\p{L}/u', wp_strip_all_tags( $html ) ) ) {
			continue;
		}
		$new                   = $visit( ++$counter['n'], trim( $html ) );
		$html                  = str_replace( trim( $html ), $new, $html );
		$block['innerHTML']    = $html;
		$block['innerContent'] = array( $html );
	}
	unset( $block );
	return $blocks;
}

/** @return array<string,string> key => source text of one post. */
function llm_localizator_post_strings( WP_Post $post ) {
	$prefix  = 'post' . $post->ID . '.';
	$strings = array();
	if ( '' !== trim( $post->post_title ) ) {
		$strings[ $prefix . 'title' ] = $post->post_title;
	}
	if ( '' !== trim( $post->post_excerpt ) ) {
		$strings[ $prefix . 'excerpt' ] = $post->post_excerpt;
	}
	$counter = array( 'n' => 0 );
	llm_localizator_walk_blocks(
		parse_blocks( $post->post_content ),
		function ( $n, $html ) use ( &$strings, $prefix ) {
			$strings[ $prefix . 'block' . $n ] = $html;
			return $html;
		},
		$counter
	);
	return $strings;
}

/** The server's translations for one language, or an error message. */
function llm_localizator_fetch_bundle( $locale ) {
	$s = llm_localizator_settings();
	if ( ! llm_localizator_is_loopback( $s['base_url'] ) ) {
		return __( 'The server address must be a loopback address.', 'llm-localizator' );
	}
	$query = array(
		'locale'    => $locale,
		'namespace' => LLM_LOCALIZATOR_POSTS_NS,
	);
	if ( '' !== $s['project'] ) {
		$query['project'] = $s['project'];
	}
	$response = wp_remote_get(
		add_query_arg( array_map( 'rawurlencode', $query ), untrailingslashit( $s['base_url'] ) . '/api/bundle' ),
		array(
			'timeout' => 120,
			'headers' => array( 'X-LLM-Token' => $s['token'] ),
		)
	);
	if ( is_wp_error( $response ) ) {
		return $response->get_error_message();
	}
	$body = json_decode( wp_remote_retrieve_body( $response ), true );
	if ( ! is_array( $body ) || empty( $body['ok'] ) ) {
		return isset( $body['error'] ) ? (string) $body['error'] : sprintf( 'HTTP %d', (int) wp_remote_retrieve_response_code( $response ) );
	}
	return (array) ( $body['messages'][ LLM_LOCALIZATOR_POSTS_NS ] ?? array() );
}

/** Creates the draft translation of $post, or refreshes it while it is still a draft. */
function llm_localizator_create_draft( WP_Post $post, $locale ) {
	$source = llm_localizator_post_strings( $post );
	$bundle = llm_localizator_fetch_bundle( $locale );
	if ( ! is_array( $bundle ) ) {
		return array( 'error', $bundle );
	}
	$missing = array_diff_key( $source, $bundle );
	if ( $missing ) {
		/* translators: 1: number of texts, 2: language code */
		return array( 'warning', sprintf( __( 'Not translated yet: %1$d texts for %2$s. Send the post, translate it, then try again.', 'llm-localizator' ), count( $missing ), $locale ) );
	}

	$prefix  = 'post' . $post->ID . '.';
	$counter = array( 'n' => 0 );
	$blocks  = llm_localizator_walk_blocks(
		parse_blocks( $post->post_content ),
		function ( $n, $html ) use ( $bundle, $prefix ) {
			return (string) ( $bundle[ $prefix . 'block' . $n ] ?? $html );
		},
		$counter
	);

	$existing = get_posts(
		array(
			'post_type'   => $post->post_type,
			'post_status' => 'any',
			'numberposts' => 1,
			'meta_query'  => array( // phpcs:ignore WordPress.DB.SlowDBQuery.slow_db_query_meta_query
				array(
					'key'   => '_llm_localizator_source',
					'value' => $post->ID . ':' . $locale,
				),
			),
		)
	);
	if ( $existing && 'draft' !== $existing[0]->post_status ) {
		return array( 'warning', __( 'A translation of this post exists and is no longer a draft, so it was left unchanged.', 'llm-localizator' ) );
	}

	$data = array(
		'post_type'    => $post->post_type,
		'post_status'  => 'draft',
		'post_title'   => wp_strip_all_tags( (string) ( $bundle[ $prefix . 'title' ] ?? $post->post_title ) ),
		'post_excerpt' => (string) ( $bundle[ $prefix . 'excerpt' ] ?? $post->post_excerpt ),
		'post_content' => serialize_blocks( $blocks ),
		'post_author'  => get_current_user_id(),
	);
	if ( $existing ) {
		$data['ID'] = $existing[0]->ID;
	}
	// Model output is untrusted: strip scripts and event handlers whatever the current user may post.
	$data['post_content'] = wp_kses_post( $data['post_content'] );
	$data['post_excerpt'] = wp_kses_post( $data['post_excerpt'] );

	$id = wp_insert_post( wp_slash( $data ), true );
	if ( is_wp_error( $id ) ) {
		return array( 'error', $id->get_error_message() );
	}
	update_post_meta( $id, '_llm_localizator_source', $post->ID . ':' . $locale );
	/* translators: %d: post ID */
	return array( 'success', sprintf( __( 'Draft ready (post %d). Review it before you publish.', 'llm-localizator' ), $id ) );
}

/** Handles the two post actions of the tools page. Capability and nonce are checked by the caller. */
function llm_localizator_handle_posts_action( $action ) {
	// phpcs:disable WordPress.Security.NonceVerification.Missing
	$post   = isset( $_POST['post_id'] ) ? get_post( absint( $_POST['post_id'] ) ) : null;
	$locale = isset( $_POST['post_locale'] ) ? sanitize_text_field( wp_unslash( $_POST['post_locale'] ) ) : '';
	// phpcs:enable
	if ( ! $post || ! in_array( $post->post_type, array( 'post', 'page' ), true ) ) {
		return array( array( 'error', __( 'Choose a post or page.', 'llm-localizator' ) ) );
	}

	if ( 'send_post' === $action ) {
		$strings = llm_localizator_post_strings( $post );
		if ( ! $strings ) {
			return array( array( 'error', __( 'This post has no text to translate.', 'llm-localizator' ) ) );
		}
		$r = llm_localizator_post( '/api/push-strings', array( 'namespace' => LLM_LOCALIZATOR_POSTS_NS, 'strings' => $strings ) );
		if ( ! $r['ok'] ) {
			return array( array( 'error', $r['error'] ? $r['error'] : (string) ( $r['body']['summary'] ?? '' ) ) );
		}
		/* translators: 1: strings added, 2: strings updated */
		return array( array( 'success', sprintf( __( 'Sent: %1$d new, %2$d changed texts. Now translate them (llm-localizator translate).', 'llm-localizator' ), (int) ( $r['body']['added'] ?? 0 ), (int) ( $r['body']['updated'] ?? 0 ) ) ) );
	}

	if ( ! preg_match( '/^[A-Za-z]{2,3}([_-][A-Za-z0-9]{2,8})*$/', $locale ) ) {
		return array( array( 'error', __( 'Enter a language code such as pl or de.', 'llm-localizator' ) ) );
	}
	return array( llm_localizator_create_draft( $post, $locale ) );
}

/** The "Posts and pages" part of the tools page; sits inside its form. */
function llm_localizator_posts_section() {
	$posts = get_posts(
		array(
			'post_type'   => array( 'post', 'page' ),
			'post_status' => array( 'publish', 'draft', 'private' ),
			'numberposts' => 100,
		)
	);
	?>
	<h2><?php esc_html_e( 'Posts and pages', 'llm-localizator' ); ?></h2>
	<p><?php esc_html_e( 'Send the texts of a post, translate them with llm-localizator, then create a draft copy in that language. The original is not changed.', 'llm-localizator' ); ?></p>
	<p>
		<select name="post_id" aria-label="<?php esc_attr_e( 'Post or page', 'llm-localizator' ); ?>">
			<?php foreach ( $posts as $p ) : ?>
				<option value="<?php echo esc_attr( $p->ID ); ?>"><?php echo esc_html( '#' . $p->ID . ' ' . $p->post_title ); ?></option>
			<?php endforeach; ?>
		</select>
		<input name="post_locale" size="8" placeholder="pl" aria-label="<?php esc_attr_e( 'Language code', 'llm-localizator' ); ?>">
		<button class="button" name="llm_localizator_action" value="send_post"><?php esc_html_e( 'Send texts', 'llm-localizator' ); ?></button>
		<button class="button" name="llm_localizator_action" value="draft_post"><?php esc_html_e( 'Create translated draft', 'llm-localizator' ); ?></button>
	</p>
	<?php
}

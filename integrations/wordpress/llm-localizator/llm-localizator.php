<?php
/**
 * Plugin Name:       LLM Localizator
 * Plugin URI:        https://github.com/wwylon/llm-localizator
 * Description:       Check translation coverage and push theme or plugin strings to your own llm-localizator server running on this computer.
 * Version:           0.2.0
 * Requires at least: 6.5
 * Requires PHP:      7.4
 * Author:            wwylon
 * Author URI:        https://github.com/wwylon
 * License:           MIT
 * License URI:       https://opensource.org/licenses/MIT
 * Text Domain:       llm-localizator
 *
 * Talks only to a loopback address (127.0.0.1, localhost, ::1): the llm-localizator server on the same computer.
 * It does not work when WordPress runs inside Docker (wp-env, a container), because there 127.0.0.1 is the
 * container, not your computer.
 */

if ( ! defined( 'ABSPATH' ) ) {
	exit;
}

define( 'LLM_LOCALIZATOR_OPTION', 'llm_localizator_settings' );
require_once __DIR__ . '/includes/posts.php';

/** Settings with defaults. */
function llm_localizator_settings() {
	$saved = get_option( LLM_LOCALIZATOR_OPTION, array() );
	return wp_parse_args(
		is_array( $saved ) ? $saved : array(),
		array(
			'base_url' => 'http://127.0.0.1:8770',
			'project'  => '',
			'token'    => '',
			'pot'      => '',
			'domain'   => '',
		)
	);
}

/** True for http(s) URLs on a loopback host only. */
function llm_localizator_is_loopback( $url ) {
	$parts = wp_parse_url( $url );
	if ( empty( $parts['scheme'] ) || ! in_array( $parts['scheme'], array( 'http', 'https' ), true ) ) {
		return false;
	}
	$host = isset( $parts['host'] ) ? strtolower( trim( $parts['host'], '[]' ) ) : '';
	return in_array( $host, array( '127.0.0.1', 'localhost', '::1' ), true );
}

/**
 * POST JSON to the local server. wp_remote_post, not wp_safe_remote_post: the safe variant refuses loopback
 * addresses on purpose, and loopback is the only place this plugin may talk to.
 *
 * @return array{ok:bool,body:array,error:string}
 */
function llm_localizator_post( $path, array $payload ) {
	$s = llm_localizator_settings();
	if ( ! llm_localizator_is_loopback( $s['base_url'] ) ) {
		return array( 'ok' => false, 'body' => array(), 'error' => __( 'The server address must be a loopback address.', 'llm-localizator' ) );
	}
	if ( '' !== $s['project'] ) {
		$payload['project'] = $s['project'];
	}
	$response = wp_remote_post(
		untrailingslashit( $s['base_url'] ) . $path,
		array(
			'timeout' => 120,
			'headers' => array(
				'Content-Type' => 'application/json',
				'X-LLM-Token'  => $s['token'],
			),
			'body'    => wp_json_encode( $payload ),
		)
	);
	if ( is_wp_error( $response ) ) {
		return array( 'ok' => false, 'body' => array(), 'error' => $response->get_error_message() );
	}
	$body = json_decode( wp_remote_retrieve_body( $response ), true );
	$code = (int) wp_remote_retrieve_response_code( $response );
	if ( ! is_array( $body ) ) {
		return array( 'ok' => false, 'body' => array(), 'error' => sprintf( 'HTTP %d', $code ) );
	}
	return array( 'ok' => $code < 400, 'body' => $body, 'error' => isset( $body['error'] ) ? (string) $body['error'] : '' );
}

/**
 * Source strings of a .pot file: msgid => msgid (msgctxt becomes "ctxt\x04msgid", as gettext keys it).
 * Small reader for what `wp i18n make-pot` writes; multi-line strings are joined.
 */
function llm_localizator_read_pot( $file ) {
	$strings = array();
	$lines   = file( $file, FILE_IGNORE_NEW_LINES );
	if ( false === $lines ) {
		return $strings;
	}
	$ctxt  = null;
	$msgid = null;
	$field = '';
	$flush = function () use ( &$strings, &$ctxt, &$msgid ) {
		if ( null !== $msgid && '' !== $msgid ) {
			$key             = null === $ctxt ? $msgid : $ctxt . "\x04" . $msgid;
			$strings[ $key ] = $msgid;
		}
		$ctxt  = null;
		$msgid = null;
	};
	foreach ( $lines as $line ) {
		$line = trim( $line );
		if ( '' === $line ) {
			$flush();
			$field = '';
			continue;
		}
		if ( '#' === $line[0] ) {
			continue;
		}
		if ( preg_match( '/^(msgctxt|msgid|msgid_plural|msgstr(?:\[\d+\])?)\s+"(.*)"$/', $line, $m ) ) {
			$field = $m[1];
			$value = stripcslashes( $m[2] );
			if ( 'msgctxt' === $field ) {
				$ctxt = $value;
			} elseif ( 'msgid' === $field ) {
				$msgid = $value;
			}
			continue;
		}
		if ( preg_match( '/^"(.*)"$/', $line, $m ) ) {
			if ( 'msgctxt' === $field ) {
				$ctxt .= stripcslashes( $m[1] );
			} elseif ( 'msgid' === $field ) {
				$msgid .= stripcslashes( $m[1] );
			}
		}
	}
	$flush();
	return $strings;
}

add_action(
	'admin_menu',
	function () {
		add_management_page(
			__( 'LLM Localizator', 'llm-localizator' ),
			__( 'LLM Localizator', 'llm-localizator' ),
			'manage_options',
			'llm-localizator',
			'llm_localizator_page'
		);
	}
);

/** Saves settings and runs one action; returns lines to show. */
function llm_localizator_handle_post() {
	if ( empty( $_POST['llm_localizator_action'] ) ) {
		return array();
	}
	if ( ! current_user_can( 'manage_options' ) ) {
		wp_die( esc_html__( 'You are not allowed to do this.', 'llm-localizator' ) );
	}
	check_admin_referer( 'llm_localizator' );
	$action = sanitize_key( wp_unslash( $_POST['llm_localizator_action'] ) );
	$s      = llm_localizator_settings();

	if ( 'save' === $action ) {
		$base = isset( $_POST['base_url'] ) ? esc_url_raw( wp_unslash( $_POST['base_url'] ) ) : $s['base_url'];
		if ( ! llm_localizator_is_loopback( $base ) ) {
			return array( array( 'error', __( 'Not saved: the server address must be 127.0.0.1, localhost or ::1.', 'llm-localizator' ) ) );
		}
		$s['base_url'] = $base;
		$s['project']  = isset( $_POST['project'] ) ? sanitize_text_field( wp_unslash( $_POST['project'] ) ) : '';
		$s['pot']      = isset( $_POST['pot'] ) ? sanitize_text_field( wp_unslash( $_POST['pot'] ) ) : '';
		$s['domain']   = isset( $_POST['domain'] ) ? sanitize_key( wp_unslash( $_POST['domain'] ) ) : '';
		$new_token     = isset( $_POST['token'] ) ? sanitize_text_field( wp_unslash( $_POST['token'] ) ) : '';
		if ( '' !== $new_token ) {
			$s['token'] = $new_token; // an empty field keeps the stored token; it is never shown again
		}
		update_option( LLM_LOCALIZATOR_OPTION, $s, false );
		return array( array( 'success', __( 'Settings saved.', 'llm-localizator' ) ) );
	}

	if ( in_array( $action, array( 'status', 'validate', 'compile' ), true ) ) {
		$r = llm_localizator_post( '/api/ops/' . $action, array() );
		if ( ! $r['ok'] && empty( $r['body']['summary'] ) ) {
			return array( array( 'error', $r['error'] ) );
		}
		$out = array( array( ! empty( $r['body']['ok'] ) ? 'success' : 'warning', (string) ( $r['body']['summary'] ?? '' ) ) );
		foreach ( array_slice( (array) ( $r['body']['lines'] ?? array() ), 0, 200 ) as $line ) {
			$out[] = array( 'line', (string) $line );
		}
		// Validate reports counts per check (V01: 4); the check list is in the llm-localizator docs.
		foreach ( (array) ( $r['body']['data']['byCheck'] ?? array() ) as $check => $count ) {
			$out[] = array( 'line', sprintf( '%s: %d', (string) $check, (int) $count ) );
		}
		return $out;
	}

	if ( 'send_post' === $action || 'draft_post' === $action ) {
		return llm_localizator_handle_posts_action( $action );
	}

	if ( 'push' === $action ) {
		$pot = realpath( WP_CONTENT_DIR . '/' . ltrim( $s['pot'], '/' ) );
		$root = realpath( WP_CONTENT_DIR );
		if ( false === $pot || false === $root || 0 !== strpos( $pot, $root . DIRECTORY_SEPARATOR ) || '.pot' !== substr( $pot, -4 ) ) {
			return array( array( 'error', __( 'Set the .pot file path (inside wp-content) first.', 'llm-localizator' ) ) );
		}
		$strings = llm_localizator_read_pot( $pot );
		if ( ! $strings ) {
			return array( array( 'error', __( 'No strings found in the .pot file.', 'llm-localizator' ) ) );
		}
		$r = llm_localizator_post( '/api/push-strings', array( 'namespace' => $s['domain'], 'strings' => $strings ) );
		if ( ! $r['ok'] ) {
			return array( array( 'error', $r['error'] ? $r['error'] : (string) ( $r['body']['summary'] ?? '' ) ) );
		}
		/* translators: 1: strings added, 2: strings updated */
		return array( array( 'success', sprintf( __( 'Pushed: %1$d added, %2$d updated.', 'llm-localizator' ), (int) ( $r['body']['added'] ?? 0 ), (int) ( $r['body']['updated'] ?? 0 ) ) ) );
	}
	return array();
}

function llm_localizator_page() {
	if ( ! current_user_can( 'manage_options' ) ) {
		return;
	}
	$messages = llm_localizator_handle_post();
	$s        = llm_localizator_settings();
	?>
	<div class="wrap">
		<h1><?php esc_html_e( 'LLM Localizator', 'llm-localizator' ); ?></h1>
		<p><?php esc_html_e( 'Works with the llm-localizator server running on this computer (llm-localizator web). Nothing is sent anywhere else.', 'llm-localizator' ); ?></p>
		<?php foreach ( $messages as $m ) : ?>
			<?php if ( 'line' === $m[0] ) : ?>
				<code style="display:block"><?php echo esc_html( $m[1] ); ?></code>
			<?php else : ?>
				<div class="notice notice-<?php echo esc_attr( $m[0] ); ?>"><p><?php echo esc_html( $m[1] ); ?></p></div>
			<?php endif; ?>
		<?php endforeach; ?>

		<form method="post">
			<?php wp_nonce_field( 'llm_localizator' ); ?>
			<table class="form-table" role="presentation">
				<tr><th scope="row"><label for="llm-base"><?php esc_html_e( 'Server address', 'llm-localizator' ); ?></label></th>
					<td><input id="llm-base" name="base_url" type="url" class="regular-text" value="<?php echo esc_attr( $s['base_url'] ); ?>"></td></tr>
				<tr><th scope="row"><label for="llm-project"><?php esc_html_e( 'Project name', 'llm-localizator' ); ?></label></th>
					<td><input id="llm-project" name="project" class="regular-text" value="<?php echo esc_attr( $s['project'] ); ?>"></td></tr>
				<tr><th scope="row"><label for="llm-token"><?php esc_html_e( 'Session token', 'llm-localizator' ); ?></label></th>
					<td><input id="llm-token" name="token" type="password" class="regular-text" autocomplete="off" value="">
						<p class="description"><?php echo esc_html( '' !== $s['token'] ? __( 'A token is saved. Leave empty to keep it.', 'llm-localizator' ) : __( 'The token the server prints when it starts.', 'llm-localizator' ) ); ?></p></td></tr>
				<tr><th scope="row"><label for="llm-pot"><?php esc_html_e( '.pot file (inside wp-content)', 'llm-localizator' ); ?></label></th>
					<td><input id="llm-pot" name="pot" class="regular-text" placeholder="themes/my-theme/languages/my-theme.pot" value="<?php echo esc_attr( $s['pot'] ); ?>"></td></tr>
				<tr><th scope="row"><label for="llm-domain"><?php esc_html_e( 'Text domain', 'llm-localizator' ); ?></label></th>
					<td><input id="llm-domain" name="domain" class="regular-text" value="<?php echo esc_attr( $s['domain'] ); ?>"></td></tr>
			</table>
			<p>
				<button class="button button-primary" name="llm_localizator_action" value="save"><?php esc_html_e( 'Save settings', 'llm-localizator' ); ?></button>
				<button class="button" name="llm_localizator_action" value="status"><?php esc_html_e( 'Coverage', 'llm-localizator' ); ?></button>
				<button class="button" name="llm_localizator_action" value="validate"><?php esc_html_e( 'Check translations', 'llm-localizator' ); ?></button>
				<button class="button" name="llm_localizator_action" value="push"><?php esc_html_e( 'Push strings from .pot', 'llm-localizator' ); ?></button>
			</p>

			<h2><?php esc_html_e( 'After translating', 'llm-localizator' ); ?></h2>
			<p><?php esc_html_e( 'Write the files WordPress loads (.mo, .l10n.php and the script JSON files) into the project folder:', 'llm-localizator' ); ?></p>
			<p><button class="button" name="llm_localizator_action" value="compile"><?php esc_html_e( 'Write language files', 'llm-localizator' ); ?></button></p>
			<p class="description"><?php esc_html_e( 'The same as running llm-localizator compile in a terminal.', 'llm-localizator' ); ?></p>
			<?php llm_localizator_posts_section(); ?>
		</form>
	</div>
	<?php
}

package dev.llmlocalizator.idea;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.IOException;
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.InvalidPathException;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;

/** Talks to a local llm-localizator server (loopback only). No IDE classes, so it can be tested on its own. */
public final class Client {
    public record Hit(String file, int line, String text, String confidence) {
        @Override
        public String toString() {
            return file + ":" + line + "  " + text + (confidence.isEmpty() ? "" : "  (" + confidence + ")");
        }
    }

    private final String base;
    private final String token;
    private final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(10)).build();

    public Client(String baseUrl, String token) {
        this.base = baseUrl.replaceAll("/+$", "");
        this.token = token;
        String host = URI.create(this.base).getHost();
        if (host == null || !Set.of("127.0.0.1", "localhost", "[::1]").contains(host.toLowerCase())) {
            throw new IllegalArgumentException("The server address must be 127.0.0.1, localhost or ::1: " + baseUrl);
        }
    }

    private JsonObject call(String path, JsonObject body) throws IOException, InterruptedException {
        HttpRequest.Builder request = HttpRequest.newBuilder(URI.create(base + path))
                .timeout(Duration.ofMinutes(10))
                .header("Content-Type", "application/json")
                .header("X-LLM-Token", token);
        if (body != null) {
            request.POST(HttpRequest.BodyPublishers.ofString(body.toString(), StandardCharsets.UTF_8));
        }
        HttpResponse<String> response = http.send(request.build(), HttpResponse.BodyHandlers.ofString(StandardCharsets.UTF_8));
        try {
            return JsonParser.parseString(response.body()).getAsJsonObject();
        } catch (RuntimeException notJson) {
            throw new IOException("HTTP " + response.statusCode() + " from " + path);
        }
    }

    /** Name of the server project whose folder is {@code folder}, or "" (the server's default project). */
    public String projectFor(String folder) throws IOException, InterruptedException {
        JsonObject body = call("/api/projects", null);
        if (body.get("projects") instanceof JsonArray rows) {
            for (JsonElement row : rows) {
                JsonObject project = row.getAsJsonObject();
                if (samePath(text(project, "root"), folder)) {
                    return text(project, "name");
                }
            }
        }
        return "";
    }

    static boolean samePath(String a, String b) {
        if (a.isEmpty() || b == null) {
            return false;
        }
        try {
            return Path.of(a).normalize().toString().replace('\\', '/')
                    .equalsIgnoreCase(Path.of(b).normalize().toString().replace('\\', '/'));
        } catch (InvalidPathException e) {
            return false;
        }
    }

    private JsonObject op(String command, String project) throws IOException, InterruptedException {
        JsonObject body = new JsonObject();
        if (!project.isEmpty()) {
            body.addProperty("project", project);
        }
        if (command.equals("agent-hardcoded")) {
            body.addProperty("fmt", "json");
        }
        return call("/api/ops/" + command, body);
    }

    /** Summary and lines of a status or validate run. A check that finds problems is a normal result. */
    public String report(String command, String project) throws IOException, InterruptedException {
        JsonObject body = op(command, project);
        StringBuilder out = new StringBuilder(text(body, "summary").isEmpty() ? text(body, "error") : text(body, "summary"));
        if (body.get("lines") instanceof JsonArray lines) {
            for (JsonElement line : lines) {
                out.append('\n').append(line.getAsString());
            }
        }
        return out.toString();
    }

    public List<Hit> hardcoded(String project) throws IOException, InterruptedException {
        JsonObject body = op("agent-hardcoded", project);
        List<Hit> hits = new ArrayList<>();
        if (body.get("data") instanceof JsonObject data && data.get("hits") instanceof JsonArray rows) {
            for (JsonElement row : rows) {
                JsonObject hit = row.getAsJsonObject();
                hits.add(new Hit(text(hit, "file"), hit.get("line").getAsInt(), text(hit, "text"), text(hit, "confidence")));
            }
        } else if (!text(body, "error").isEmpty()) {
            throw new IOException(text(body, "error"));
        }
        hits.sort((x, y) -> x.file().equals(y.file()) ? Integer.compare(x.line(), y.line()) : x.file().compareTo(y.file()));
        return hits;
    }

    private static String text(JsonObject object, String field) {
        JsonElement value = object.get(field);
        return value == null || value.isJsonNull() ? "" : value.getAsString();
    }
}

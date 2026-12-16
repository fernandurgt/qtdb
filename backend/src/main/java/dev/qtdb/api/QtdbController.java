package dev.qtdb.api;

import com.fasterxml.jackson.databind.JsonNode;
import jakarta.validation.constraints.Pattern;
import org.springframework.http.CacheControl;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

import java.time.Duration;
import java.util.List;
import java.util.Map;

/**
 * Read-only API over qtdb analysis artefacts (simulated data).
 * Profile slugs are allowlist-validated; responses are cacheable because
 * artefacts only change when the Python batch pipeline regenerates them.
 */
@Validated
@RestController
@RequestMapping("/api")
public class QtdbController {

    private static final CacheControl CACHE =
            CacheControl.maxAge(Duration.ofHours(1)).cachePublic();

    private final ArtefactService artefacts;

    public QtdbController(ArtefactService artefacts) {
        this.artefacts = artefacts;
    }

    @GetMapping("/info")
    public Map<String, Object> info() {
        JsonNode snapshot = artefacts.snapshot();
        return Map.of(
                "service", "qtdb-api",
                "qtdbVersion", snapshot.path("qtdb_version").asText(),
                "ruleVersion", snapshot.path("rule_version").asText(),
                "generatedAt", snapshot.path("generated_at").asText(),
                "dataLabel", snapshot.path("data_label").asText(),
                "disclaimer", snapshot.path("disclaimer").asText(),
                "profiles", artefacts.profileSlugs());
    }

    @GetMapping("/profiles")
    public List<String> profiles() {
        return artefacts.profileSlugs();
    }

    @GetMapping("/profiles/{slug}")
    public ResponseEntity<JsonNode> profile(
            @PathVariable @Pattern(regexp = "[a-z][a-z0-9-]{0,40}") String slug) {
        return ResponseEntity.ok().cacheControl(CACHE).body(artefacts.profile(slug));
    }

    @GetMapping("/profiles/{slug}/findings")
    public ResponseEntity<JsonNode> findings(
            @PathVariable @Pattern(regexp = "[a-z][a-z0-9-]{0,40}") String slug) {
        return ResponseEntity.ok().cacheControl(CACHE)
                .body(artefacts.profile(slug).path("findings"));
    }

    @GetMapping("/profiles/{slug}/cbom")
    public ResponseEntity<JsonNode> cbom(
            @PathVariable @Pattern(regexp = "[a-z][a-z0-9-]{0,40}") String slug) {
        return ResponseEntity.ok().cacheControl(CACHE)
                .body(artefacts.profile(slug).path("cbom"));
    }

    @GetMapping("/benchmark")
    public ResponseEntity<JsonNode> benchmark() {
        return ResponseEntity.ok().cacheControl(CACHE).body(artefacts.benchmark());
    }

    @GetMapping("/ml-stats")
    public ResponseEntity<JsonNode> mlStats() {
        return ResponseEntity.ok().cacheControl(CACHE)
                .body(artefacts.snapshot().path("ml_stats"));
    }
}

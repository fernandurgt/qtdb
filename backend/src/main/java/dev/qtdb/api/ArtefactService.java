package dev.qtdb.api;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.annotation.PostConstruct;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;

/**
 * Loads the JSON artefacts produced by the Python core (snapshot + benchmark)
 * once at startup and serves them read-only. The Java layer never recomputes
 * risk: Python is the single source of truth for analysis, Java is the
 * enterprise serving layer (validation, security headers, rate limiting).
 */
@Service
public class ArtefactService {

    private final ObjectMapper mapper;
    private final Path snapshotPath;
    private final Path benchmarkPath;

    private JsonNode snapshot;
    private JsonNode benchmark;

    public ArtefactService(ObjectMapper mapper,
                           @Value("${qtdb.snapshot-path}") String snapshotPath,
                           @Value("${qtdb.benchmark-path}") String benchmarkPath) {
        this.mapper = mapper;
        this.snapshotPath = Path.of(snapshotPath);
        this.benchmarkPath = Path.of(benchmarkPath);
    }

    @PostConstruct
    void load() throws IOException {
        this.snapshot = read(snapshotPath);
        this.benchmark = Files.exists(benchmarkPath) ? read(benchmarkPath) : null;
    }

    private JsonNode read(Path path) throws IOException {
        try (var in = Files.newInputStream(path)) {
            return mapper.readTree(in);
        }
    }

    public JsonNode snapshot() {
        return snapshot;
    }

    public JsonNode benchmark() {
        if (benchmark == null) {
            throw new ArtefactNotFoundException("benchmark artefact not available");
        }
        return benchmark;
    }

    /**
     * Stable profile slugs (API/URL identifiers, e.g. "finance"). The
     * snapshot's "name" field is display text and must never
     * be used as an identifier.
     */
    public List<String> profileSlugs() {
        List<String> slugs = new ArrayList<>();
        snapshot.path("profiles").forEach(p -> slugs.add(p.path("slug").asText()));
        return slugs;
    }

    public JsonNode profile(String slug) {
        for (JsonNode profile : snapshot.path("profiles")) {
            if (profile.path("slug").asText().equals(slug)) {
                return profile;
            }
        }
        throw new ArtefactNotFoundException("unknown profile: " + slug);
    }
}

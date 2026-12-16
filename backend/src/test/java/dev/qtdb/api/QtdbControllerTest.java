package dev.qtdb.api;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
@TestPropertySource(properties = {
        "qtdb.snapshot-path=src/test/resources/snapshot.json",
        "qtdb.benchmark-path=src/test/resources/benchmark.json"
})
class QtdbControllerTest {

    @Autowired
    MockMvc mvc;

    @Test
    void infoExposesVersionAndDisclaimer() throws Exception {
        mvc.perform(get("/api/info"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.service").value("qtdb-api"))
                .andExpect(jsonPath("$.disclaimer").exists())
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));
    }

    @Test
    void knownProfileIsServedBySlug() throws Exception {
        // slug is the stable API identifier; name stays display text.
        mvc.perform(get("/api/profiles/finance"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.slug").value("finance"))
                .andExpect(jsonPath("$.name").value("Financial Institution"));
        mvc.perform(get("/api/profiles"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$[0]").value("finance"))
                .andExpect(jsonPath("$[1]").value("healthcare"))
                .andExpect(jsonPath("$[2]").value("logistics"));
    }

    @Test
    void unknownProfileIs404Problem() throws Exception {
        mvc.perform(get("/api/profiles/nope"))
                .andExpect(status().isNotFound())
                .andExpect(jsonPath("$.status").value(404));
    }

    @Test
    void invalidProfileNameIs400() throws Exception {
        mvc.perform(get("/api/profiles/Finance_UPPER"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void cbomAndBenchmarkAndMlStatsAreServed() throws Exception {
        mvc.perform(get("/api/profiles/finance/cbom"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.bomFormat").value("CycloneDX"));
        mvc.perform(get("/api/benchmark"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.rows").exists());
        mvc.perform(get("/api/ml-stats"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.anomaly_detection.model").exists());
    }

    @Test
    void healthIsUp() throws Exception {
        mvc.perform(get("/actuator/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"));
    }
}

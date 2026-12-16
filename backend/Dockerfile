# Multi-stage: Maven build, then a slim JRE runtime as non-root.
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
COPY src ./src
# No `dependency:go-offline`: it resolves the dependency plugin's own
# transitive tree and failed on Maven Central in CI. `package` resolves
# exactly what the build needs; the BuildKit cache mount keeps ~/.m2
# warm between rebuilds without a separate offline step.
RUN --mount=type=cache,target=/root/.m2 mvn -q -B -DskipTests package

FROM eclipse-temurin:21-jre-alpine
RUN addgroup -S qtdb && adduser -S qtdb -G qtdb
WORKDIR /app
COPY --from=build /build/target/qtdb-api-*.jar app.jar
USER qtdb
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]

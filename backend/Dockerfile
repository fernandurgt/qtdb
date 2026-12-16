# Multi-stage: Maven build, then a slim JRE runtime as non-root.
FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
RUN mvn -q -B dependency:go-offline
COPY src ./src
RUN mvn -q -B -DskipTests package

FROM eclipse-temurin:21-jre-alpine
RUN addgroup -S qtdb && adduser -S qtdb -G qtdb
WORKDIR /app
COPY --from=build /build/target/qtdb-api-*.jar app.jar
USER qtdb
EXPOSE 8080
ENTRYPOINT ["java", "-jar", "app.jar"]

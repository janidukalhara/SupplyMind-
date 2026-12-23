FROM maven:3.9-eclipse-temurin-21 AS build
WORKDIR /build
COPY pom.xml .
COPY src src/
RUN mvn -B -DskipTests package
FROM eclipse-temurin:21-jre
WORKDIR /srv
COPY --from=build /build/target/supplymind-1.0.0.jar app.jar
USER 10001
EXPOSE 8080
ENTRYPOINT ["java","-Xms64m","-Xmx260m","-XX:ActiveProcessorCount=2","-jar","app.jar"]

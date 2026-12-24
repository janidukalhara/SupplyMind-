package ai.supply;

import jakarta.servlet.*;
import jakarta.servlet.http.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.util.*;
import org.springframework.boot.*;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.boot.autoconfigure.security.servlet.UserDetailsServiceAutoConfiguration;
import org.springframework.context.annotation.Bean;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.core.authority.SimpleGrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.crypto.bcrypt.BCryptPasswordEncoder;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;
import org.springframework.web.cors.*;
import org.springframework.web.filter.OncePerRequestFilter;

@org.springframework.scheduling.annotation.EnableScheduling
@SpringBootApplication(exclude = UserDetailsServiceAutoConfiguration.class)
public class App {

  public static void main(String[] args) {
    SpringApplication.run(App.class, args);
  }

  static String env(String key, String fallback) {
    return System.getenv().getOrDefault(key, fallback);
  }

  static String digest(String value) {
    try {
      return HexFormat.of().formatHex(
        MessageDigest.getInstance("SHA-256").digest(
          value.getBytes(StandardCharsets.UTF_8)
        )
      );
    } catch (NoSuchAlgorithmException e) {
      throw new IllegalStateException(e);
    }
  }

  @Bean
  BCryptPasswordEncoder passwords() {
    return new BCryptPasswordEncoder(11);
  }

  @Bean
  SecurityFilterChain security(
    HttpSecurity http,
    JdbcTemplate db
  ) throws Exception {
    var cors = new CorsConfiguration();
    cors.setAllowedOrigins(
      List.of(env("WEB_ORIGIN", "http://localhost:3000").split(","))
    );
    cors.setAllowedMethods(List.of("GET", "POST", "OPTIONS"));
    cors.setAllowedHeaders(List.of("Content-Type", "Authorization"));
    var source = new UrlBasedCorsConfigurationSource();
    source.registerCorsConfiguration("/**", cors);
    // Only explicit Authorization headers are accepted. No cookie or HTTP Basic authentication.
    var bearer = new OncePerRequestFilter() {
      protected void doFilterInternal(
        HttpServletRequest r,
        HttpServletResponse res,
        FilterChain chain
      ) throws ServletException, IOException {
        res.setHeader("Cache-Control", "no-store");
        if ("POST".equals(r.getMethod())) {
          long max = Set.of("/api/preview", "/api/activate").contains(
            r.getRequestURI()
          )
            ? 2900000
            : 100000;
          if (r.getContentLengthLong() > max) {
            res.sendError(413);
            return;
          }
          if (r.getContentLengthLong() < 0) {
            res.sendError(411);
            return;
          }
        }
        String h = r.getHeader("Authorization");
        if (h != null && h.startsWith("Bearer ") && h.length() < 150) {
          db.query(
            "select username,role from users join tokens using(username) where digest=? and expires>now() and active",
            (org.springframework.jdbc.core.RowCallbackHandler) row ->
              SecurityContextHolder.getContext().setAuthentication(
                UsernamePasswordAuthenticationToken.authenticated(
                  row.getString(1),
                  null,
                  List.of(new SimpleGrantedAuthority(row.getString(2)))
                )
              ),
            digest(h.substring(7))
          );
        }
        chain.doFilter(r, res);
      }
    };
    return http
      .cors(c -> c.configurationSource(source))
      .csrf(c -> c.disable())
      .sessionManagement(c ->
        c.sessionCreationPolicy(SessionCreationPolicy.STATELESS)
      )
      .authorizeHttpRequests(a ->
        a
          .requestMatchers("/health", "/api/login")
          .permitAll()
          .anyRequest()
          .authenticated()
      )
      .exceptionHandling(e ->
        e.authenticationEntryPoint((r, s, x) -> s.sendError(401))
      )
      .addFilterBefore(bearer, UsernamePasswordAuthenticationFilter.class)
      .build();
  }
}

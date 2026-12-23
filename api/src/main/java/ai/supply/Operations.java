package ai.supply;

import static ai.supply.App.*;

import com.fasterxml.jackson.databind.*;
import java.io.*;
import java.net.URI;
import java.net.http.*;
import java.security.SecureRandom;
import java.time.*;
import java.util.*;
import org.springframework.boot.*;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.*;
import org.springframework.security.core.Authentication;
import org.springframework.security.crypto.password.PasswordEncoder;
import org.springframework.stereotype.*;
import org.springframework.transaction.annotation.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.server.ResponseStatusException;

@RestController
public class Operations implements ApplicationRunner {

  private final JdbcTemplate db;
  private final PasswordEncoder passwords;
  private final ObjectMapper json;
  private final HttpClient http = HttpClient.newBuilder()
    .version(HttpClient.Version.HTTP_1_1)
    .connectTimeout(Duration.ofSeconds(3))
    .build();
  private final SecureRandom random = new SecureRandom();
  private JsonNode seed;

  public Operations(
    JdbcTemplate db,
    PasswordEncoder passwords,
    ObjectMapper json
  ) {
    this.db = db;
    this.passwords = passwords;
    this.json = json;
  }

  static void check(boolean ok, String message) {
    if (!ok) throw new ResponseStatusException(HttpStatus.BAD_REQUEST, message);
  }

  static void allow(String role, String... roles) {
    if (
      !role.equals("admin") && !Arrays.asList(roles).contains(role)
    ) throw new ResponseStatusException(
      HttpStatus.FORBIDDEN,
      "Permission denied"
    );
  }

  static int number(JsonNode x, String key, int min, int max) {
    var v = x.path(key);
    check(
      v.isIntegralNumber() &&
        v.canConvertToInt() &&
        v.asInt() >= min &&
        v.asInt() <= max,
      "Invalid " + key
    );
    return v.asInt();
  }

  static String field(JsonNode x, String key, int max) {
    String v = x.path(key).asText("").trim();
    check(!v.isEmpty() && v.length() <= max, "Invalid " + key);
    return v;
  }

  static String role(Authentication user) {
    return user.getAuthorities().iterator().next().getAuthority();
  }

  static int ceilPack(int need, int pack) {
    return ((Math.max(0, need) + pack - 1) / pack) * pack;
  }

  int scalar(String sql, Object... args) {
    return db.queryForObject(sql, Integer.class, args);
  }

  @Override
  @Transactional
  public void run(ApplicationArguments unused) throws Exception {
    seed = json.readTree(getClass().getResourceAsStream("/seed.json"));
    db.queryForObject(
      "select rev from revision where id=1 for update",
      Integer.class
    );
    if (scalar("select count(*) from users") == 0) {
      String pw = env("ADMIN_PASSWORD", "");
      if (
        !pw.equals(pw.trim()) ||
        pw.getBytes(java.nio.charset.StandardCharsets.UTF_8).length > 72 ||
        pw.length() < 12 ||
        pw.length() > 64
      ) throw new IllegalStateException(
        "Set ADMIN_PASSWORD to 12-64 characters"
      );
      db.update(
        "insert into users(username,hash,role) values('admin',?,'admin')",
        passwords.encode(pw)
      );
      for (var s : seed.path("suppliers"))
        db.update(
          "insert into suppliers values(?,?,?,?)",
          s.get("id").asInt(),
          s.get("name").asText(),
          s.get("lead").asInt(),
          s.get("contact").asText()
        );
      for (var a : seed.path("items")) {
        int i = a.get("id").asInt();
        db.update(
          "insert into stock values(?,?,?,?,?,?,?)",
          i,
          a.get("site").asInt(),
          a.get("sku").asInt(),
          a.get("supplier").asInt(),
          a.get("capacity").asInt(),
          a.get("cost").asInt(),
          a.get("pack").asInt()
        );
        for (var lot : a.path("lots"))
          add(
            i,
            lot.get("qty").asInt(),
            lot.get("expiry").asInt(),
            "Opening balance",
            "system"
          );
      }
    }
  }

  @ExceptionHandler(ResponseStatusException.class)
  public org.springframework.http.ResponseEntity<?> error(
    ResponseStatusException e
  ) {
    return org.springframework.http.ResponseEntity.status(
      e.getStatusCode()
    ).body(Map.of("error", String.valueOf(e.getReason())));
  }

  @ExceptionHandler(
    org.springframework.dao.DataIntegrityViolationException.class
  )
  @ResponseStatus(HttpStatus.CONFLICT)
  public Map<String, String> conflict() {
    return Map.of("error", "Duplicate or invalid record");
  }

  @GetMapping("/health")
  public Map<String, Boolean> health() {
    return Map.of("ready", seed != null && scalar("select 1") == 1);
  }

  private final Deque<Long> attempts = new ArrayDeque<>();

  @PostMapping("/api/login")
  public Map<String, String> login(@RequestBody JsonNode body) {
    synchronized (attempts) {
      long now = System.currentTimeMillis();
      while (!attempts.isEmpty() && attempts.peek() < now - 60000)
        attempts.remove();
      if (attempts.size() >= 40) throw new ResponseStatusException(
        HttpStatus.TOO_MANY_REQUESTS,
        "Try again later"
      );
      attempts.add(now);
    }
    String name = field(body, "username", 48);
    var hashes = db.queryForList(
      "select hash from users where username=? and active",
      String.class,
      name
    );
    if (
      hashes.isEmpty() ||
      !passwords.matches(field(body, "password", 64), hashes.getFirst())
    ) throw new ResponseStatusException(
      HttpStatus.UNAUTHORIZED,
      "Invalid credentials"
    );
    byte[] bytes = new byte[32];
    random.nextBytes(bytes);
    String token = HexFormat.of().formatHex(bytes);
    db.update("delete from tokens where expires<=now()");
    db.update(
      "insert into tokens values(?,?,now()+interval '8 hours')",
      digest(token),
      name
    );
    return Map.of("token", token);
  }

  @PostMapping("/api/logout")
  public Map<String, Boolean> logout(
    @RequestHeader("Authorization") String auth
  ) {
    db.update("delete from tokens where digest=?", digest(auth.substring(7)));
    return Map.of("ok", true);
  }

  @GetMapping("/api/state")
  @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
  public Map<String, Object> state(Authentication user) {
    var result = new HashMap<String, Object>();
    result.put("rev", scalar("select rev from revision where id=1"));
    result.put("username", user.getName());
    result.put("role", role(user));
    result.put(
      "suppliers",
      db.queryForList("select * from suppliers order by id")
    );
    result.put(
      "lots",
      db.queryForList("select * from lots where qty>0 order by expiry,id")
    );
    result.put(
      "orders",
      db.queryForList("select * from orders order by id desc")
    );
    result.put(
      "transfers",
      db.queryForList("select * from transfers order by id desc")
    );
    result.put(
      "events",
      db.queryForList("select * from events order by id desc limit 500")
    );
    result.put(
      "acks",
      db.queryForList("select code from acknowledged", String.class)
    );
    result.put(
      "scenarios",
      db.queryForList("select * from scenarios order by id desc")
    );
    if (role(user).equals("admin")) {
      result.put(
        "users",
        db.queryForList(
          "select username,role,active from users order by username"
        )
      );
      result.put(
        "audit",
        db.queryForList(
          "select actor,operation,detail,created from actions order by id desc limit 200"
        )
      );
    }
    return result;
  }

  void add(int item, int qty, int expiry, String reason, String actor) {
    check(qty > 0 && expiry > 0, "Invalid lot");
    check(
      scalar(
        "select capacity-(select coalesce(sum(qty),0) from lots where item=?) from stock where id=?",
        item,
        item
      ) >= qty,
      "Not enough storage"
    );
    db.update(
      "insert into lots(item,qty,expiry) values(?,?,?)",
      item,
      qty,
      expiry
    );
    db.update(
      "insert into events(item,delta,reason,actor) values(?,?,?,?)",
      item,
      qty,
      reason,
      actor
    );
  }

  int take(int item, int amount, String reason, String actor) {
    int left = amount,
      expiry = Integer.MAX_VALUE;
    for (var row : db.queryForList(
      "select * from lots where item=? and qty>0 order by expiry,id for update",
      item
    )) {
      int qty = Math.min(left, (int) row.get("qty"));
      db.update("update lots set qty=qty-? where id=?", qty, row.get("id"));
      expiry = Math.min(expiry, (int) row.get("expiry"));
      left -= qty;
      if (left == 0) break;
    }
    check(left == 0, "Insufficient stock");
    db.update(
      "insert into events(item,delta,reason,actor) values(?,?,?,?)",
      item,
      -amount,
      reason,
      actor
    );
    return expiry;
  }

  @Transactional
  @PostMapping("/api/command")
  public Map<String, Object> command(
    @RequestBody JsonNode x,
    Authentication user
  ) {
    String actor = user.getName(),
      r = role(user),
      op = field(x, "op", 32);
    int rev = scalar("select rev from revision where id=1 for update");
    String key = field(x, "key", 36);
    check(
      key.matches("[a-fA-F0-9]{8}(-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"),
      "Invalid request key"
    );
    UUID uuid = UUID.fromString(key);
    String detail =
      x.path("id").asText("") +
      " " +
      x.path("qty").asText("") +
      " " +
      x.path("username").asText("");
    String fingerprint = digest(x.toString());
    if (scalar("select count(*) from actions where request_id=?", uuid) > 0) {
      check(
        scalar(
          "select count(*) from actions where request_id=? and actor=? and fingerprint=?",
          uuid,
          actor,
          fingerprint
        ) == 1,
        "Key conflict"
      );
      return Map.of("rev", rev, "duplicate", true);
    }
    if (
      number(x, "rev", 0, Integer.MAX_VALUE) != rev
    ) throw new ResponseStatusException(
      HttpStatus.CONFLICT,
      "Data changed. Refreshed the workspace. Review and retry."
    );
    int id = x.has("id") ? number(x, "id", 1, 10000000) : 0;
    int qty = x.has("qty") ? number(x, "qty", 1, 1000000) : 0;
    if (Set.of("draft", "adjust", "transfer").contains(op)) {
      check(
        qty > 0 && scalar("select count(*) from stock where id=?", id) == 1,
        "Choose a valid product and quantity"
      );
    }
    switch (op) {
      case "draft" -> {
        allow(r, "planner", "manager");
        var s = db.queryForMap(
          "select pack,cost,lead,capacity from stock join suppliers on supplier=suppliers.id where stock.id=?",
          id
        );
        check(
          qty % (int) s.get("pack") == 0 && qty <= (int) s.get("capacity"),
          "Invalid pack or capacity"
        );
        db.update(
          "insert into orders(item,qty,status,eta,created_by,price) values(?,?,'Draft',?,?,?)",
          id,
          qty,
          s.get("lead"),
          actor,
          s.get("cost")
        );
      }
      case "approve", "send", "cancel", "receive" -> {
        if (op.equals("receive")) allow(r, "warehouse");
        else allow(r, "manager");
        var orders = db.queryForList(
          "select * from orders where id=? for update",
          id
        );
        check(!orders.isEmpty(), "Order not found");
        var order = orders.getFirst();
        String status = (String) order.get("status");
        int total = (int) order.get("qty"),
          received = (int) order.get("received");
        if (op.equals("approve") && status.equals("Draft")) status = "Approved";
        else if (op.equals("send") && status.equals("Approved")) status =
          "Sent";
        else if (
          op.equals("cancel") &&
          !List.of("Closed", "Cancelled").contains(status)
        ) status = "Cancelled";
        else if (
          op.equals("receive") && List.of("Sent", "Partial").contains(status)
        ) {
          check(
            qty > 0 && received + qty <= total,
            "Quantity exceeds outstanding order"
          );
          add(
            (int) order.get("item"),
            qty,
            number(x, "expiry", 1, 365),
            "Receipt PO-" + id,
            actor
          );
          received += qty;
          status = received == total ? "Closed" : "Partial";
        } else throw new ResponseStatusException(
          HttpStatus.CONFLICT,
          "Invalid order transition"
        );
        db.update(
          "update orders set received=?,status=? where id=?",
          received,
          status,
          id
        );
      }
      case "adjust" -> {
        allow(r, "warehouse");
        String reason = field(x, "reason", 120);
        if (x.path("out").asBoolean()) take(id, qty, reason, actor);
        else add(id, qty, number(x, "expiry", 1, 365), reason, actor);
      }
      case "transfer" -> {
        allow(r, "warehouse", "manager");
        int dest = number(x, "destination", 1, 1000000);
        check(
          id != dest &&
            scalar(
              "select count(*) from stock where id=? and sku=(select sku from stock where id=?)",
              dest,
              id
            ) == 1,
          "Mismatch"
        );
        check(
          scalar(
            "select capacity-(select coalesce(sum(qty),0) from lots where item=?)-(select coalesce(sum(qty),0) from transfers where destination=? and status='Transit') from stock where id=?",
            dest,
            dest,
            dest
          ) >= qty,
          "Destination full"
        );
        int expiry = take(id, qty, "Dispatch to " + dest, actor);
        db.update(
          "insert into transfers(item,destination,qty,expiry,status) values(?,?,?,?,'Transit')",
          id,
          dest,
          qty,
          expiry
        );
      }
      case "arrive" -> {
        allow(r, "warehouse");
        var list = db.queryForList(
          "select * from transfers where id=? and status='Transit'",
          id
        );
        check(!list.isEmpty(), "No outstanding shipment");
        var t = list.getFirst();
        add(
          (int) t.get("destination"),
          (int) t.get("qty"),
          (int) t.get("expiry"),
          "Arrival " + id,
          actor
        );
        db.update("update transfers set status='Received' where id=?", id);
      }
      case "supplier" -> {
        allow(r, "manager");
        check(
          db.update(
            "update suppliers set name=?,lead=?,contact=? where id=?",
            field(x, "name", 64),
            number(x, "lead", 1, 6),
            field(x, "contact", 120),
            id
          ) == 1,
          "Unknown supplier"
        );
      }
      case "ack" -> {
        allow(r, "manager", "planner", "warehouse");
        db.update(
          "insert into acknowledged values(?) on conflict do nothing",
          field(x, "code", 80)
        );
      }
      case "scenario" -> {
        allow(r, "planner", "manager");
        check(
          x.path("inputs").isObject() &&
            x.path("inputs").toString().length() < 2048,
          "Invalid scenario"
        );
        var opts = x.path("inputs");
        number(opts, "shock", -40, 100);
        number(opts, "fuel", 0, 100);
        number(opts, "delay", 0, 6);
        number(opts, "buffer", 0, 50);
        number(opts, "budget", 0, 10000000);
        number(opts, "closed", 0, 3);
        db.update(
          "insert into scenarios(name,inputs,actor) values(?,?,?)",
          field(x, "name", 64),
          x.path("inputs").toString(),
          actor
        );
      }
      case "account" -> {
        allow(r);
        String name = field(x, "username", 48),
          role = field(x, "role", 20);
        check(
          name.matches("[A-Za-z0-9_.-]{3,48}") &&
            !name.equals("admin") &&
            List.of("planner", "viewer", "manager", "warehouse").contains(role),
          "Invalid user or role"
        );
        if (x.has("password")) {
          String pw = field(x, "password", 64);
          check(
            pw.length() >= 12 &&
              pw.getBytes(java.nio.charset.StandardCharsets.UTF_8).length <= 72,
            "Use 12-64 characters, at most 72 bytes"
          );
          db.update(
            "insert into users(username,role,hash) values(?,?,?)",
            name,
            role,
            passwords.encode(pw)
          );
        } else {
          check(
            db.update(
              "update users set active=?,role=? where username=?",
              x.path("active").asBoolean(),
              role,
              name
            ) == 1,
            "Unknown user"
          );
          db.update("delete from tokens where username=?", name);
        }
      }
      default -> throw new ResponseStatusException(
        HttpStatus.BAD_REQUEST,
        "Unknown command"
      );
    }
    db.update(
      "insert into actions(request_id,actor,operation,detail,fingerprint) values(?,?,?,?,?)",
      uuid,
      actor,
      op,
      detail,
      fingerprint
    );
    db.update("update revision set rev=rev+1 where id=1");
    return Map.of("rev", rev + 1);
  }

  @PostMapping("/api/engine/{action}")
  public JsonNode engine(
    @PathVariable String action,
    @RequestBody JsonNode body
  ) {
    check(
      Set.of("optimize", "forecast").contains(action) &&
        body.toString().length() < 60000,
      "Unknown engine or large request"
    );
    try {
      var request = HttpRequest.newBuilder(
        URI.create(env("ENGINE_URL", "http://localhost:8000") + "/" + action)
      )
        .timeout(Duration.ofSeconds(10))
        .header("Content-Type", "application/json")
        .header("X-Engine-Key", env("ENGINE_KEY", "local"))
        .POST(HttpRequest.BodyPublishers.ofString(body.toString()))
        .build();
      var res = http.send(request, HttpResponse.BodyHandlers.ofString());
      check(res.statusCode() == 200, "Engine rejected request");
      return json.readTree(res.body());
    } catch (IOException | InterruptedException e) {
      throw new ResponseStatusException(
        HttpStatus.SERVICE_UNAVAILABLE,
        "Prediction engine unavailable"
      );
    }
  }
}

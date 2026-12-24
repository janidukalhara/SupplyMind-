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
    return Map.of("ready", seed != null && scalar("select count(*) from public.users where username='admin'") == 1);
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
    check(
      field(body, "password", 64)
        .getBytes(java.nio.charset.StandardCharsets.UTF_8)
        .length <= 72,
      "Invalid credentials"
    );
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
    var sc = scope(user, false);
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
          "select username,role,active from public.users where company=? order by username",
          sc.company()
        )
      );
      result.put(
        "audit",
        db.queryForList(
          "select actor,operation,detail,created from actions order by id desc limit 200"
        )
      );
    }
    hydrate(result, sc);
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
    var sc = scope(user, true);
    int rev = scalar("select rev from revision where id=1 for update");
    if (
      sc.workspace() != x.path("workspace").asInt(0)
    ) throw new ResponseStatusException(
      HttpStatus.CONFLICT,
      "The active dataset changed. Refresh and review the new records."
    );
    check(x.toString().length() < 65000, "Command too large");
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
    var auditBody =
      (com.fasterxml.jackson.databind.node.ObjectNode) x.deepCopy();
    auditBody.remove("password");
    String fingerprint = digest(auditBody.toString());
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
        number(opts, "closed", 0, 100000);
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
            "insert into public.users(username,role,hash,company) values(?,?,?,?)",
            name,
            role,
            passwords.encode(pw),
            sc.company()
          );
        } else {
          check(
            db.update(
              "update public.users set active=?,role=? where username=? and company=? and role<>'admin'",
              x.path("active").asBoolean(),
              role,
              name,
              sc.company()
            ) == 1,
            "Unknown user"
          );
          db.update("delete from public.tokens where username=?", name);
        }
      }
      default -> businessCommand(sc, op, x, id, r, actor);
    }
    if (sc.workspace() > 0 && op.equals("send")) db.update(
      "update orders o set vendor=s.supplier,promised=(select origin from calendar)+v.lead,eta=v.lead from stock s join suppliers v on v.id=s.supplier where o.item=s.id and o.id=?",
      id
    );
    if (sc.workspace() > 0 && op.equals("receive")) db.update(
      "update orders set completed=(select origin from calendar) where id=? and status='Closed'",
      id
    );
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

  // The authenticated account owns the company selection. No schema name comes from the browser.
  record Scope(int company, int workspace, String name, String recipient) {}

  Scope scope(Authentication user, boolean write) {
    var s = db.queryForObject(
      "select c.id,c.workspace,c.name,c.recipient from public.companies c join public.users u on u.company=c.id where u.username=? and u.active" +
        (write ? " for update of c" : ""),
      (rs, i) ->
        new Scope(rs.getInt(1), rs.getInt(2), rs.getString(3), rs.getString(4)),
      user.getName()
    );
    if (s.workspace() > 0) path(s.workspace());
    return s;
  }

  void path(int id) {
    check(id > 0, "Invalid workspace");
    db.execute("set local search_path to sm_" + id);
  }

  JsonNode parsed(String value) {
    try {
      return json.readTree(value);
    } catch (Exception e) {
      throw new IllegalStateException("Invalid stored data");
    }
  }

  LocalDate origin() {
    return db.queryForObject(
      "select origin from calendar where id=1",
      LocalDate.class
    );
  }

  static String label(JsonNode x, String key) {
    check(x.path(key).isTextual(), "Invalid " + key);
    String v = field(x, key, 64);
    check(
      v.chars().noneMatch(Character::isISOControl) &&
        !"=+-@".contains(v.substring(0, 1)),
      "Use plain text for " + key
    );
    return v;
  }

  @PostMapping("/api/preview")
  public Map<String, Object> preview(
    @RequestBody JsonNode x,
    Authentication user
  ) {
    allow(role(user));
    JsonNode data = parseFile(x);
    return Map.of(
      "origin",
      data.get("origin"),
      "rows",
      data.get("rows"),
      "series",
      data.get("items").size(),
      "sites",
      data.get("sites"),
      "vendors",
      data.get("suppliers").size(),
      "sample",
      data.get("items").get(0),
      "digest",
      digest(x.path("data").asText())
    );
  }

  JsonNode parseFile(JsonNode x) {
    check(
      x.path("data").isTextual() && x.path("data").asText().length() <= 2796204,
      "Upload a file of 2 MiB or less."
    );
    return internal(
      "business/parse",
      json.valueToTree(
        Map.of("data", x.get("data"), "filename", field(x, "filename", 250))
      )
    );
  }

  @Transactional
  @PostMapping("/api/activate")
  public Map<String, Object> activate(
    @RequestBody JsonNode x,
    Authentication user
  ) throws IOException {
    allow(role(user));
    var s = scope(user, true);
    String hash = digest(x.path("data").asText());
    check(
      hash.equals(field(x, "digest", 64)) && x.path("confirm").asBoolean(),
      "Review and confirm the file first."
    );
    int prev = scalar("select rev from revision where id=1 for update");
    check(
      prev == number(x, "rev", 0, Integer.MAX_VALUE) &&
        s.workspace() == number(x, "workspace", 0, Integer.MAX_VALUE),
      "Ledger changed. Reload and preview again."
    );
    String company = label(x, "company");
    boolean fresh = x.path("fresh").asBoolean();
    int tenant = s.company();
    if (fresh) {
      check(
        user.getName().equals("admin"),
        "Only the installation administrator can create a company."
      );
      String name = field(x, "username", 48),
        pw = field(x, "password", 64);
      check(
        name.matches("[A-Za-z0-9_.-]{3,48}") &&
          pw.length() >= 12 &&
          pw.getBytes(java.nio.charset.StandardCharsets.UTF_8).length <= 72,
        "Check the new company username and password."
      );
      tenant = scalar(
        "insert into public.companies(name) values(?) returning id",
        company
      );
      db.update(
        "insert into public.users(username,hash,role,company) values(?,?,'admin',?)",
        name,
        passwords.encode(pw),
        tenant
      );
    } else if (s.workspace() > 0) {
      check(
        s.name().equals(company) &&
          s.name().equals(x.path("confirmation").asText()),
        "Type the current company name to replace its snapshot."
      );
      check(
        scalar(
          "select count(*) from orders where status not in ('Closed','Cancelled')"
        ) == 0 &&
          scalar("select count(*) from transfers where status='Transit'") == 0,
        "Complete open orders and transfers first."
      );
    }
    var data = parseFile(x);
    if (!fresh && s.workspace() == 0) {
      db.update(
        "delete from public.tokens where username in (select username from public.users where company=? and username<>?)",
        tenant,
        user.getName()
      );
      db.update(
        "update public.users set active=false where company=? and username<>?",
        tenant,
        user.getName()
      );
    }
    int workspace = scalar("select nextval('public.dataset_id')");
    db.execute("create schema sm_" + workspace);
    path(workspace);
    try (var stream = getClass().getResourceAsStream("/tenant.sql")) {
      for (String sql : new String(
        stream.readAllBytes(),
        java.nio.charset.StandardCharsets.UTF_8
      ).split(";"))
        if (!sql.isBlank()) db.execute(sql);
    }
    LocalDate end = LocalDate.parse(data.path("origin").asText());
    db.update("insert into calendar values(1,?)", end);
    for (var site : data.path("sites"))
      db.update("insert into locations(name) values(?)", site.asText());
    int supplier = 0;
    for (var v : data.path("suppliers"))
      db.update(
        "insert into suppliers values(?,?,?,?)",
        ++supplier,
        v.get("name").asText(),
        v.get("lead").asInt(),
        ""
      );
    int id = 0;
    for (var b : data.path("items")) {
      int sku = b.get("sku").asInt();
      db.update(
        "insert into products(id,code,name) values(?,?,?) on conflict(id) do nothing",
        sku,
        b.get("code").asText(),
        b.get("name").asText()
      );
      db.update(
        "insert into stock values(?,?,?,?,?,?,?)",
        ++id,
        b.get("site").asInt(),
        sku,
        b.get("supplier").asInt(),
        b.get("capacity").asInt(),
        b.get("cost").asInt(),
        b.get("pack").asInt()
      );
      if (b.get("qty").asInt() > 0) add(
        id,
        b.get("qty").asInt(),
        b.get("expiry").asInt(),
        "Imported balance",
        user.getName()
      );
      List<Object[]> batch = new ArrayList<>();
      for (int i = 0, n = b.get("sales").size(); i < n; i++) batch.add(
        new Object[] {
          id,
          end.minusDays(n - 1 - i),
          b.get("sales").get(i).asInt(),
          b.get("outages").get(i).asInt(),
        }
      );
      db.batchUpdate("insert into sales values(?,?,?,?)", batch);
    }
    db.execute(
      "select setval(pg_get_serial_sequence('products','id'),(select max(id) from products))"
    );
    db.update("update revision set rev=? where id=1", prev + 1);
    db.update(
      "insert into actions(request_id,actor,operation,detail) values(?,?,?,?)",
      UUID.randomUUID(),
      user.getName(),
      "activate",
      data.get("rows").asText() + " sales records"
    );
    db.update(
      "insert into public.activations(workspace,company,actor,rows,source_digest) values(?,?,?,?,?)",
      workspace,
      tenant,
      user.getName(),
      data.get("rows").asInt(),
      hash
    );
    db.update(
      "update public.companies set name=?,workspace=? where id=?",
      company,
      workspace,
      tenant
    );
    retrain(
      new Scope(tenant, workspace, company, fresh ? null : s.recipient())
    );
    return Map.of("created", fresh, "company", company, "workspace", workspace);
  }

  List<Map<String, Object>> histories() {
    return db
      .queryForList(
        """
          select b.id, coalesce(json_agg(q.units order by q.day) filter(where q.day is not null),'[]')::text as sales,
          coalesce(json_agg(q.outage order by q.day) filter(where q.day is not null),'[]')::text as outages from stock b
          left join sales q on q.item=b.id and q.day>(select origin-400 from calendar) group by b.id order by b.id
        """
      )
      .stream()
      .map(row -> {
        for (String k : List.of("sales", "outages"))
          row.put(k, parsed((String) row.get(k)));
        return row;
      })
      .toList();
  }

  Map<String, Object> drift() {
    var m = db.queryForMap(
      """
      with errors as (select (select origin from calendar)-day as age,abs(predicted-actual) as diff from actual_error)
      select count(distinct age) filter(where age<28) as days, avg(diff) filter(where age<7) as recent,
      avg(diff) filter(where age between 7 and 27) as prior from errors
      """
    );
    boolean ready = ((Number) m.get("days")).intValue() == 28;
    boolean alert =
      ready &&
      ((Number) m.get("recent")).doubleValue() >
        Math.max(0.01, ((Number) m.get("prior")).doubleValue() * 1.3);
    m.put("alert", alert);
    return m;
  }

  void retrain(Scope s) {
    var h = histories();
    check(!h.isEmpty(), "Retain at least one stocked item.");
    var result = (com.fasterxml.jackson.databind.node.ObjectNode) internal(
      "business/fit",
      json.valueToTree(Map.of("origin", origin().toString(), "items", h))
    );
    String model = result.remove("model").asText();
    int run = scalar(
      "insert into runs(origin,model,details) values(?,?,?::jsonb) returning id",
      origin(),
      model,
      result.toString()
    );
    db.update("delete from runs where id<=?", run - 30);
    if (s.recipient() != null) {
      List<String> alerts = new ArrayList<>();
      if (Boolean.TRUE.equals(drift().get("alert"))) alerts.add(
        "Forecast MAE increased by over 30%. Review model performance."
      );
      for (var b : result.path("results")) {
        int id = b.get("id").asInt();
        int qty = scalar(
          "select coalesce(sum(qty),0) from lots where item=?",
          id
        );
        double need = 0;
        for (var d : b.path("forecast")) need += d.asDouble();
        if (
          qty < need || qty == 0 || Math.abs(b.path("drift").asDouble()) >= 30
        ) {
          String title = db.queryForObject(
            "select l.name||' / '||p.code from stock s join products p on p.id=s.sku join locations l on l.id=s.site where s.id=?",
            String.class,
            id
          );
          alerts.add(
            title +
              " — on hand " +
              qty +
              ", forecast " +
              Math.round(need) +
              ", recent demand change " +
              b.path("drift").asText("unavailable")
          );
        }
      }
      if (!alerts.isEmpty()) db.update(
        "insert into public.mail_queue(company,workspace,recipient,body) values(?,?,?,?)",
        s.company(),
        s.workspace(),
        s.recipient(),
        s.name() + " as of " + origin() + "\n" + String.join("\n", alerts)
      );
    }
  }

  List<Map<String, Object>> performance() {
    return db.queryForList(
      """
        select v.id,v.name,count(o.id) as ordered, count(o.completed) as closed,
        count(*) filter(where o.completed<=o.promised) as ontime,
        coalesce(sum(o.qty),0) as requested,coalesce(sum(o.received),0) as received,
        count(*) filter(where o.completed is null and o.promised<(select origin from calendar)) as overdue
        from suppliers v left join orders o on o.vendor=v.id and o.status<>'Cancelled' group by v.id order by v.id
      """
    );
  }

  void hydrate(Map<String, Object> state, Scope s) {
    state.put("workspace", s.workspace());
    state.put("company", s.name());
    if (s.workspace() == 0) return;
    var run = db.queryForMap(
      "select id,details::text as details,created from runs order by id desc limit 1"
    );
    var data = parsed((String) run.get("details"));
    state.put("analysis", data);
    state.put("run", run.get("id"));
    state.put("trained", run.get("created"));
    state.put(
      "catalog",
      db.queryForList(
        "select s.*,p.name,p.code from stock s join products p on s.sku=p.id order by s.id"
      )
    );
    state.put(
      "locations",
      db.queryForList("select * from locations order by id")
    );
    state.put("errorDrift", drift());
    state.put("history", histories());
    state.put("performance", performance());
    if ("admin".equals(state.get("role"))) {
      state.put("recipient", s.recipient());
      state.put(
        "mail",
        db.queryForList(
          "select status,created from public.mail_queue where workspace=? order by id desc limit 5",
          s.workspace()
        )
      );
    }
  }

  void businessCommand(
    Scope s,
    String op,
    JsonNode x,
    int id,
    String r,
    String actor
  ) {
    check(s.workspace() > 0, "Activate a business dataset first.");
    switch (op) {
      case "location" -> {
        allow(r, "manager");
        String name = label(x, "name");
        if (id == 0) {
          check(
            scalar("select count(*) from locations") < 12,
            "Up to 12 locations."
          );
          db.update("insert into locations(name) values(?)", name);
        } else check(
          db.update("update locations set name=? where id=?", name, id) == 1,
          "Unknown warehouse"
        );
      }
      case "removeLocation" -> {
        allow(r, "manager");
        check(
          scalar("select count(*) from stock where site=?", id) == 0,
          "Remove or move all products first."
        );
        check(
          db.update("delete from locations where id=?", id) == 1,
          "Unknown warehouse"
        );
      }
      case "vendor" -> {
        allow(r, "manager");
        db.update(
          "insert into suppliers select coalesce(max(id),0)+1,?,?,? from suppliers",
          label(x, "name"),
          number(x, "lead", 1, 6),
          field(x, "contact", 120)
        );
      }
      case "product" -> {
        allow(r, "manager");
        String code = label(x, "code"),
          name = label(x, "name");
        int site = number(x, "site", 1, 100000),
          vendor = number(x, "supplier", 1, 100000),
          capacity = number(x, "capacity", 1, 100000),
          cost = number(x, "cost", 1, 100000),
          pack = number(x, "pack", 1, Math.min(1000, capacity));
        check(
          scalar("select count(*) from locations where id=?", site) == 1 &&
            scalar("select count(*) from suppliers where id=?", vendor) == 1,
          "Unknown warehouse or supplier"
        );
        if (id == 0) {
          check(scalar("select count(*) from stock") < 100, "Up to 100 items.");
          int sku = scalar(
            "insert into products(code,name) values(?,?) on conflict(code) do update set code=excluded.code returning id",
            code,
            name
          );
          check(
            scalar(
              "select count(*) from products where id=? and name=?",
              sku,
              name
            ) == 1,
            "Use the existing name for this SKU"
          );
          int next = scalar(
            "select greatest(coalesce(max(id),0),coalesce((select max(item) from events),0))+1 from stock"
          );
          db.update(
            "insert into stock values(?,?,?,?,?,?,?)",
            next,
            site,
            sku,
            vendor,
            capacity,
            cost,
            pack
          );
          int amount = number(x, "initial", 0, capacity);
          if (amount > 0) add(
            next,
            amount,
            number(x, "expiry", 1, 365),
            "Opening balance",
            actor
          );
        } else {
          check(
            scalar(
              "select count(*) from stock where id=? and site=?",
              id,
              site
            ) == 1,
            "Keep the original warehouse"
          );
          check(
            capacity >=
              scalar("select coalesce(sum(qty),0) from lots where item=?", id) +
                scalar(
                  "select coalesce(sum(qty),0) from transfers where destination=? and status='Transit'",
                  id
                ),
            "New capacity is too small."
          );
          db.update(
            "update products set name=?,code=? where id=(select sku from stock where id=?)",
            name,
            code,
            id
          );
          db.update(
            "update stock set supplier=?,capacity=?,cost=?,pack=? where id=?",
            vendor,
            capacity,
            cost,
            pack,
            id
          );
        }
        retrain(s);
      }
      case "removeProduct" -> {
        allow(r, "manager");
        check(
          scalar("select count(*) from stock") > 1,
          "Keep at least one item."
        );
        check(
          scalar("select count(*) from events where item=?", id) +
            scalar("select count(*) from sales where item=?", id) +
            scalar("select count(*) from orders where item=?", id) +
            scalar(
              "select count(*) from transfers where item=? or destination=?",
              id,
              id
            ) ==
            0,
          "This product has history. Preserve it for audit."
        );
        check(
          db.update("delete from stock where id=?", id) == 1,
          "Unknown product"
        );
        db.update(
          "delete from products p where not exists(select 1 from stock where sku=p.id)"
        );
        retrain(s);
      }
      case "closeDay" -> {
        allow(r, "manager", "warehouse");
        LocalDate day = origin().plusDays(1);
        check(
          day.toString().equals(field(x, "day", 10)),
          "Enter the next trading date."
        );
        var lines = x.path("lines");
        check(
          lines.isArray() &&
            lines.size() == scalar("select count(*) from stock"),
          "Enter sales for every stock item."
        );
        Set<Integer> seen = new HashSet<>();
        db.update(
          "insert into events(item,delta,reason,actor) select item,-qty,'Expired',? from lots where qty>0 and expiry<=1",
          actor
        );
        db.update(
          "update lots set qty=case when expiry<=1 then 0 else qty end,expiry=greatest(1,expiry-1) where qty>0"
        );
        db.update(
          "update transfers set expiry=expiry-1 where status='Transit'"
        );
        check(
          scalar(
            "select count(*) from transfers where status='Transit' and expiry<=0"
          ) == 0,
          "Resolve expiring transfers before closing the day."
        );
        db.update(
          "update orders set eta=greatest(1,eta-1) where status in ('Sent','Partial')"
        );
        for (var l : lines) {
          int item = number(l, "item", 1, 100000),
            units = number(l, "units", 0, 50000),
            outage = number(l, "outage", 0, 16);
          check(
            seen.add(item) &&
              scalar("select count(*) from stock where id=?", item) == 1,
            "Check product IDs."
          );
          if (units > 0) take(item, units, "Sale " + day, actor);
          db.update(
            "insert into sales values(?,?,?,?)",
            item,
            day,
            units,
            outage
          );
        }
        db.update(
          """
            insert into actual_error(day,item,predicted,actual)
            select q.day,q.item,(b->'forecast'->>0)::numeric,q.units from sales q
            join jsonb_array_elements((select details->'results' from runs order by id desc limit 1)) as b on (b->>'id')::int=q.item
            where q.day=? and (b->>'observations')::int>0
          """,
          day
        );
        db.update("update calendar set origin=?", day);
        retrain(s);
      }
      case "train" -> {
        allow(r, "manager", "planner");
        retrain(s);
      }
      case "email" -> {
        allow(r);
        String email = x.path("recipient").asText("").trim();
        check(
          email.isEmpty() ||
            (email.length() <= 180 &&
              email.matches("[a-zA-Z0-9._+%-]+@[a-zA-Z0-9.-]+[.][a-zA-Z]{2,}")),
          "Invalid email."
        );
        db.update(
          "update public.companies set recipient=? where id=?",
          email.isEmpty() ? null : email,
          s.company()
        );
        db.update(
          "update public.mail_queue set status='Cancelled' where company=? and status='Queued'",
          s.company()
        );
      }
      default -> throw new ResponseStatusException(
        HttpStatus.BAD_REQUEST,
        "Unknown command"
      );
    }
  }

  @org.springframework.scheduling.annotation.Scheduled(fixedDelay = 30000)
  @Transactional
  public void deliver() {
    for (var m : db.queryForList(
      "select m.id,m.recipient,m.body from public.mail_queue m join public.companies c on m.workspace=c.workspace and m.company=c.id and m.recipient=c.recipient where m.status='Queued' order by m.id limit 3 for update of m skip locked"
    )) {
      String status = "Failed";
      try {
        status = internal("business/notify", json.valueToTree(m))
          .path("status")
          .asText("Failed");
      } catch (Exception ignored) {}
      db.update(
        "update public.mail_queue set status=? where id=?",
        status,
        m.get("id")
      );
    }
  }

  @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
  @PostMapping("/api/inference")
  public JsonNode inference(
    Authentication user,
    @RequestBody JsonNode request
  ) {
    var s = scope(user, false);
    check(s.workspace() > 0, "Import sales first.");
    int id = number(request, "id", 1, 100000);
    var item = histories()
      .stream()
      .filter(b -> b.get("id").equals(id))
      .findFirst()
      .orElseThrow(() ->
        new ResponseStatusException(HttpStatus.BAD_REQUEST, "Unknown product")
      );
    String model = db.queryForObject(
      "select case when details->>'chosen'='Company LightGBM' then model else '' end from runs order by id desc limit 1",
      String.class
    );
    return internal(
      "business/infer",
      json.valueToTree(
        Map.of("item", item, "origin", origin().toString(), "model", model)
      )
    );
  }

  @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
  @PostMapping("/api/report")
  public JsonNode report(Authentication user, @RequestBody JsonNode request) {
    var s = scope(user, false);
    check(s.workspace() > 0, "Import sales first.");
    String format = field(request, "format", 4);
    check(Set.of("pdf", "xlsx").contains(format), "Choose PDF or Excel.");
    Map<String, List<List<Object>>> tables = new LinkedHashMap<>();
    var inventory = new ArrayList<List<Object>>();
    tables.put("Inventory", inventory);
    inventory.add(
      List.of(
        "Warehouse",
        "SKU",
        "Product",
        "On hand",
        "Unit LKR",
        "7-day forecast",
        "Stock value"
      )
    );
    JsonNode results = parsed(
      db.queryForObject(
        "select details::text from runs order by id desc limit 1",
        String.class
      )
    ).path("results");
    for (var b : db.queryForList(
      "select s.id,l.name as location,p.name,p.code,s.cost,(select coalesce(sum(qty),0) from lots where item=s.id) as qty from stock s join products p on s.sku=p.id join locations l on l.id=s.site order by s.id"
    )) {
      double total = 0;
      for (var row : results)
        if (b.get("id").equals(row.path("id").asInt())) for (var val : row.path(
          "forecast"
        ))
          total += Math.round(val.asDouble());
      inventory.add(
        List.of(
          b.get("location"),
          b.get("code"),
          b.get("name"),
          b.get("qty"),
          b.get("cost"),
          Math.round(total),
          ((Number) b.get("qty")).longValue() * (int) b.get("cost")
        )
      );
    }
    var vendors = new ArrayList<List<Object>>();
    tables.put("Suppliers", vendors);
    vendors.add(
      List.of(
        "Name",
        "Orders",
        "Complete",
        "On time",
        "Overdue",
        "Requested",
        "Received"
      )
    );
    for (var v : performance())
      vendors.add(
        List.of(
          v.get("name"),
          v.get("ordered"),
          v.get("closed"),
          v.get("ontime"),
          v.get("overdue"),
          v.get("requested"),
          v.get("received")
        )
      );
    return internal(
      "business/report",
      json.valueToTree(
        Map.of(
          "format",
          format,
          "title",
          s.name() + " | " + origin(),
          "tables",
          tables
        )
      )
    );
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
    return internal(action, body);
  }

  private JsonNode internal(String action, JsonNode body) {
    try {
      var request = HttpRequest.newBuilder(
        URI.create(env("ENGINE_URL", "http://localhost:8000") + "/" + action)
      )
        .timeout(Duration.ofSeconds(60))
        .header("Content-Type", "application/json")
        .header("X-Engine-Key", env("ENGINE_KEY", ""))
        .POST(HttpRequest.BodyPublishers.ofString(body.toString()))
        .build();
      var res = http.send(request, HttpResponse.BodyHandlers.ofString());
      if (res.statusCode() == 422 && action.equals("business/parse")) check(
        false,
        json.readTree(res.body()).path("detail").asText("Invalid file")
      );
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

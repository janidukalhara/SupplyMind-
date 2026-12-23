package ai.supply;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

import java.util.*;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.web.server.ResponseStatusException;

class OperationsTest {

  @Test
  void roles() {
    assertThrows(ResponseStatusException.class, () ->
      Operations.allow("viewer", "manager")
    );
    Operations.allow("admin", "manager");
  }

  @Test
  void pack() {
    assertEquals(30, Operations.ceilPack(66 - 42, 10));
    assertEquals(0, Operations.ceilPack(-1, 6));
  }

  @Test
  void earliestExpiry() {
    var db = mock(JdbcTemplate.class);
    when(
      db.queryForList(
        "select * from lots where item=? and qty>0 order by expiry,id for update",
        4
      )
    ).thenReturn(
      List.of(
        Map.of("id", 7, "qty", 5, "expiry", 1),
        Map.of("id", 9, "qty", 10, "expiry", 8)
      )
    );
    assertEquals(
      1,
      new Operations(db, null, null).take(4, 8, "sale", "tester")
    );
    verify(db).update("update lots set qty=qty-? where id=?", 5, 7);
    verify(db).update("update lots set qty=qty-? where id=?", 3, 9);
  }
}

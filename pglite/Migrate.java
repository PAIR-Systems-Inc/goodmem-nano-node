import org.flywaydb.core.Flyway;
import org.flywaydb.database.postgresql.PostgreSQLConfigurationExtension;

public class Migrate {
  public static void main(String[] args) {
    var config = Flyway.configure()
        .dataSource("jdbc:postgresql://127.0.0.1:5432/postgres", "postgres", "isolated")
        .locations("classpath:db/migration")
        .schemas("goodmem").defaultSchema("goodmem").createSchemas(true);
    config.getPluginRegister().getExact(PostgreSQLConfigurationExtension.class)
        .setTransactionalLock(false);
    var result = config.load().migrate();
    System.out.printf("Migrations applied: %d. Version: %s%n", result.migrationsExecuted, result.targetSchemaVersion);
  }
}

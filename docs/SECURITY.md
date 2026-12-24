# Business pilot security review

## Decision

The release supports a controlled pilot with non-sensitive data. The checks below cover the repository and a local stack. They exclude cloud IAM, hosted TLS configuration, actual business records, external email delivery, independent penetration testing, infrastructure scanning and compliance certification. Complete the open checks before onboarding confidential records.

| Boundary | Implemented and reviewed | Evidence |
|---|---|---|
| Identity | BCrypt password hashing, expiring bearer tokens stored by digest in PostgreSQL, role gates, token revocation and explicit web origins | tests/integration.py |
| Company | Membership from the signed-in account, separate transaction-local schema for each snapshot, company-qualified account changes, revision and active workspace checks | tests/business_flow.py checks two companies, viewer denial and stale requests |
| Activation | Administrative preview, file digest comparison, revalidation, explicit confirmation, atomic inventory and model switch, disabling old demo users | Business API and browser tests |
| File handling | CSV/XLSX only, file and decompression bounds, one sheet, no formulas, workbook external links or VBA, schema and date checks, no user-supplied disk paths | tests/test_business.py |
| Ledger | Transactions, row locks, idempotency keys, audit metadata without password values, stock constraints, immutable historical snapshots through the application | HTTP acceptance suites |
| Engine | Shared secret with minimum length, constant-time header check, bounded request sizes, private Compose network, model checksum on the replay model | tests/test_global.py |
| Web and exports | Frame restrictions, MIME sniffing disabled, no referrer, explicit Authorization, cache restrictions on API responses, formula-like exported strings quoted | Production build, Playwright and report tests |
| Mail | Restricted recipient configuration, tenant-scoped queue, remote STARTTLS and credentials in service environment | Mock SMTP success, absent configuration and failure tests |

## Open checks for a live environment

1. **Access and isolation.** A common database role can create schemas and reach all companies. Treat the API and database administrators as trusted. Add database-enforced isolation with separate roles or databases for higher assurance. Verify backups, migration rights and restore procedures for each customer. Test a denied read, role removal and cross-company write with hosted identities. Limit workspace provisioning.
2. **Login and browser.** The local login throttle is shared per API instance. Add gateway throttling per identity and client, stronger user lifecycle controls, MFA, monitoring and a tested account-recovery path. The browser holds a bearer token in session storage. Review script injection risk and deploy a strict nonce-based script policy. Allow only the intended frontend origin. Use HTTPS on every external hop. Restrict access to the engine and rotate credentials.
3. **Ingestion.** Limit access to trusted operators. The application parses spreadsheets in memory. Add isolated workers, time and memory quotas, malware scanning where required and request limits at the proxy. Test realistic largest files with concurrent tenants and free host cold starts. Daily close currently waits on training. Review the result of a timed-out operation before retrying.
4. **Data and email.** Use aggregated sales. Configure retention for inactive schemas, model runs, backups, notifications and logs. Verify a sender and a dedicated test mailbox, check delivery limits and prevent duplicate sends before enabling real recipients. Secure database dumps and restrict exports to approved users for the business.
5. **Dependencies and infrastructure.** The local npm production audit reported zero known issues at review time. Repeat this check in CI, scan Java, Python and container dependencies, review provider IAM, confirm transport encryption and exercise migration rollback with a restored copy. Verify provider memory and SMTP access. Never commit .env, database dumps or customer files.

Review references include the OWASP [file upload guide](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) and [authorization guide](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html).

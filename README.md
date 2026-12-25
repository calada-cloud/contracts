# contracts

The shared contract of [Calada](https://github.com/calada-cloud), the open source internal cloud. It defines what every service promises and the exact shape of a request.

The API, the console, the CLI and the services do not know each other. They only know this repository.

> **Status: `v1alpha1`.** The contract may change without notice. It describes the target: each service's README says what already works.

## Example: ask for a database

```yaml
apiVersion: calada.cloud/v1alpha1
kind: Postgres
metadata:
  name: boutique-db
  namespace: boutique
spec:
  version: "18"
  resources:
    cpu: "2"
    memory: 4Gi
    storage: 50Gi
  access:
    - kind: Application
      name: boutique-api
      role: write
```

Everything else has a default:

| Setting | Default |
|---|---|
| Copies | 1 |
| Backup | Every night at 03:00 UTC, kept for 14 days |
| Recovery after deletion | 7 days |

More examples are in [`examples/`](examples).

## Services

| Repository | Service | Resource |
|---|---|---|
| `granit` | PostgreSQL | [`Postgres`](crds/postgres.yaml) |
| `gres` | File storage | To be defined |
| `basalte` | Applications | To be defined |

## Shared fields

| Field | Purpose | Required |
|---|---|---|
| `spec.resources` | What is reserved and counted against the team quota | Yes |
| `spec.access` | Who has access, and with which role. An empty list means nobody | If users or apps connect to the service |
| `spec.deletion` | How long deleted data can be recovered | If the service holds data |
| `status.conditions` | State, in the standard Kubernetes format. `Ready` is always present | Yes |
| `status.endpoint` | Address of the service. Never contains a secret | Yes |
| `status.usage` | What is actually consumed | Yes |

The exact definitions are in [`common/service.yaml`](common/service.yaml).

## API

[`openapi/calada.yaml`](openapi/calada.yaml) describes the HTTP API, in OpenAPI 3.1. The console and the API are written from it, separately.

It uses the words of the people who create services, not those of the platform: a CRD says `replicas` where the API says `copies`. Quantities, roles and limits are the same in both.

## Rules

1. **A project is a namespace.** A service belongs to exactly one project.
2. **Resources never contain secrets,** in `spec` or in `status`. People and applications connect with their identity.
3. **A resource describes the need, not the engine.** It has no field specific to the underlying tool.
4. **Changes are additive.** A new field is optional or has a default. Anything else needs a new version.
5. **The API rejects changes that could lose data,** not just the console. Storage never shrinks and versions never go down.

## Checks

Check that every CRD follows `common/service.yaml`. This needs Python 3 and PyYAML:

```sh
python3 scripts/check.py
```

Check the API description, its examples, and that its formats are those of the services:

```sh
pip install -r scripts/requirements.txt
python3 scripts/check_openapi.py
```

Apply the examples, then check that the API rejects what the contract forbids. This needs `kubectl`:

```sh
./tests/run.sh
```

> **Use a test cluster,** such as kind. The script runs against the current `kubectl` context, installs the CRDs and creates the `boutique` namespace.

## License

[Apache 2.0](LICENSE)

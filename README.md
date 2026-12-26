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
| `spec.resources` | What is reserved and counted against the quota of the project | Yes |
| `spec.access` | Who has access, and with which role. An empty list means nobody | If users or apps connect to the service |
| `spec.deletion` | How long deleted data can be recovered | If the service holds data |
| `status.conditions` | State, in the standard Kubernetes format. `Ready` is always present | Yes |
| `status.endpoint` | Address of the service inside the platform. Never contains a secret | Yes |
| `status.externalEndpoint` | Address of the service outside the platform. Never contains a secret | If the service can be reached from there |
| `status.usage` | What is actually consumed | Yes |

The exact definitions are in [`common/service.yaml`](common/service.yaml).

## Deleted services

A deleted service leaves a [`DeletedService`](crds/deleted-service.yaml) in its project until its data is erased. It is the same resource for every kind of service, and only the operator of the service creates it.

```yaml
apiVersion: calada.cloud/v1alpha1
kind: DeletedService
metadata:
  name: postgres-stats-db
  namespace: boutique
spec:
  recover: false
  deletedAt: "2026-12-22T14:05:31Z"
  source:
    kind: Postgres
    name: stats-db
    spec:
      version: "17"
      replicas: 1
      resources: { cpu: "1", memory: 2Gi, storage: 20Gi }
      deletion: { retainDays: 7 }
status:
  eraseAt: "2026-12-29T14:05:31Z"
```

1. Someone deletes the service. Before its resource disappears, the operator creates the `DeletedService` and stops the service: no connection, storage kept.
2. The operator confirms the deadline in `status.eraseAt`. Until then the field is absent, and nobody else computes it.
3. To get the service back, set `spec.recover` to `true`. The operator creates the service again from `source.spec`, with its data and without any access, then deletes the `DeletedService`.
4. Otherwise, at `status.eraseAt`, the operator erases the data, then deletes the `DeletedService`.

With `retainDays: 0`, the data is erased at once and there is no `DeletedService`.

While a `DeletedService` exists, the operator refuses a new service of the same kind and name.

`spec.deletedAt` and `spec.source` never change, and `spec.recover` never goes back to `false`. `source.spec` is the `spec` of the service without `access`. It holds no secret.

## API

[`openapi/calada.yaml`](openapi/calada.yaml) describes the HTTP API, in OpenAPI 3.1. The console and the API are written from it, separately.

It uses the words of the people who create services, not those of the platform: a CRD says `replicas` where the API says `copies`. Quantities, roles and limits are the same in both.

Who can do what comes from the project:

- An organization has members, teams, projects and a quota.
- A project belongs to one organization. It has its own share of the quota, and gives a role, `owner`, `developer` or `viewer`, to people and to teams.
- A team is only a group of people.
- The owners of an organization are owners of all its projects.
- A role on a project does not give the data of its services. `spec.access` does.

## Rules

1. **A project is a namespace.** A service belongs to exactly one project.
2. **Resources never contain secrets,** in `spec` or in `status`. People and applications connect with their identity.
3. **A resource describes the need, not the engine.** It has no field specific to the underlying tool.
4. **Changes are additive.** A new field is optional or has a default. Anything else needs a new version.
5. **The API rejects changes that could lose data,** not just the console. Storage never shrinks and versions never go down.

## Checks

Check that the CRD of every service follows `common/service.yaml`. This needs Python 3 and PyYAML:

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

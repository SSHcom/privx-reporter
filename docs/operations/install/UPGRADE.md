# Upgrading

How to upgrade an existing installation. Follow the section for your deployment model:

- [Standalone](#standalone)
  - [Going back to the previous version](#going-back-to-the-previous-version)
- [Distributed](#distributed)

## Standalone

Upgrading is straightforward: get the new Docker images, run the new installer over the existing installation and recreate the containers. If you want the option to revert to the old version, it requires more work: step 5 must be done before upgrading. Read the [release notes](../../release-notes/) of the new version first.

These steps apply to installations of version 1.2.0 or newer. For older ones, follow the upgrade steps of the [1.2.0 release notes](../../release-notes/RELEASE-v1.2.0.md) instead.

The installer handles the contents of `/opt/reporter` as follows:

| In `/opt/reporter` | On upgrade |
| ------------------ | ---------- |
| `.env` | Kept |
| `.volumes/` (local databases) | Data is kept |
| Files that you have added | Kept |
| `docker-compose.yml`, `docker-compose-env.yml` | **Replaced**. Your own changes are lost |
| `.pg-ssl/` (certificate of the local databases) | **Replaced** with a new self-signed certificate |
| Code, `bin/`, `.env-example` | Replaced |

Database migrations are applied automatically when the Sync Server or UI starts.

In the commands below, `docker compose` refers to the [compose file](STANDALONE.md#startup) for your `ENV_SOURCE`. With `ENV_SOURCE=env`, add `-f docker-compose-env.yml` to every `docker compose` command.

Dumps protect your data if something goes wrong. Take them while the containers are running, and use the database users and names from `.env`. If you use external databases, back them up with your own tools.

### 1 ) Dump the admin database (recommended)

The admin database holds users, groups, permissions and, with `ENV_SOURCE=db`, the configuration. It can be a big job to recreate these, so back it up even if the synced data is not important to you.

```sh
docker exec reporter-admin-db pg_dump -U postgres -Fc report_admin > ~/reporter-admin.dump
chmod 600 ~/reporter-admin.dump   # it can contain passwords and keys
```

### 2 ) Dump the data database (optional)

The data database holds the synced data. Skip this step if that data is not important to you. Note that not all of it can be fetched again from PrivX.

The dump can take a long time and a lot of disk space, so check the size of the database and the free space first:

```sh
sudo du -sh /opt/reporter/.volumes/data-db/   # uncompressed size of the data database
df -h ~                                       # free space
```

The dump is compressed, so it is usually much smaller than what `du` reports.

```sh
docker exec reporter-data-db pg_dump -U postgres -Fc report_data > ~/reporter-data.dump
```

### 3 ) Stop the containers

```sh
cd /opt/reporter
docker compose down
```

### 4 ) Save your compose files

The installer replaces them, so keep a copy to compare with:

```sh
mkdir -p ~/reporter-compose
cp /opt/reporter/docker-compose*.yml ~/reporter-compose/
```

### 5 ) Prepare for reverting (optional)

Skip this step if you do not need the option to revert.

Archive the installation without the local databases, and tag the current images, because pulling `latest` replaces them. Also add an `--exclude` for the report or backup directory if it is large and inside `/opt/reporter`.

```sh
VERSION=$(awk -F= '$1 == "version" {print $2}' /opt/reporter/.info)
sudo tar -C /opt --exclude=reporter/.volumes -czf ~/reporter-$VERSION.tar.gz reporter
sudo chmod 600 ~/reporter-$VERSION.tar.gz   # it contains passwords and keys

for component in cli sync ui; do
  docker tag privxsshcom/privx-reporter-$component:latest privxsshcom/privx-reporter-$component:$VERSION
done
```

### 6 ) Get the new images

```sh
for component in cli sync ui; do
  docker pull privxsshcom/privx-reporter-$component:latest
done
```

### 7 ) Run the new installer

```sh
docker run --rm \
  -e INSTALL_UID=$(id -u) \
  -e INSTALL_GID=$(id -g) \
  -v /opt/reporter:/install \
  privxsshcom/privx-reporter-cli:latest
```

The on-screen instructions are for a new installation. Do not run `create_env`.

### 8 ) Restore your compose file changes

Compare your old compose file with the new one, and add your own changes to the new one. Do not copy the old file back. Typical changes are:

- [OIDC variables](STANDALONE.md#how-to-handle-oidc-environment-variables) that you uncommented
- A [UI TLS certificate](STANDALONE.md#ui-tls-certificate) volume
- The [host CA certificates](../OIDC_UI_AUTH_GUIDE.md#providers-with-an-internal-ca-or-self-signed-certificate) volume and variables
- Removed database services, when using [external databases](STANDALONE.md#using-external-databases)

```sh
diff ~/reporter-compose/docker-compose.yml /opt/reporter/docker-compose.yml
```

With `ENV_SOURCE=env`, compare `docker-compose-env.yml` instead.

### 9 ) Update the CLI and start the containers

If Python 3.13 is not the OS default, run `post_install` as described in [Python version](PYTHON_VERSION.md).

```sh
post_install --secure
docker compose up -d --build
```

`--build` rebuilds the backup service from the new code.

### 10 ) Verify

```sh
cat /opt/reporter/.info       # shows the new version
docker ps                     # all containers are up
docker logs reporter-sync     # no errors
admin migration status        # no pending migrations
```

Then sign in to the UI, and follow the upgrade notes of the release for any new settings.

### Going back to the previous version

This requires the archive and image tags from [step 5](#5--prepare-for-reverting-optional). The databases do not need to be restored when going from 1.3.0 to 1.2.0: version 1.2.0 starts with the upgraded database and does not use the new table. Check the release notes before going back from a later version.

1. If you added `login` to `SYNC_SOURCES`, remove it. Version 1.2.0 does not support it.
2. Stop the containers: `docker compose down`
3. Replace the code with the archived one. This leaves the databases in place. Replace `1.2.0` with the version that you go back to.

   ```sh
   cd /opt/reporter
   sudo rm -rf lib reports administration create_env backup_server bin .venv
   sudo tar -C /opt -xzf ~/reporter-1.2.0.tar.gz
   ```

4. Use the old images again, and start the containers:

   ```sh
   for component in cli sync ui; do
     docker tag privxsshcom/privx-reporter-$component:1.2.0 privxsshcom/privx-reporter-$component:latest
   done
   docker compose up -d --build --force-recreate
   ```

## Distributed

Read the [release notes](../../release-notes/) of the new version first, and upgrade all components to the same version.

1. Back up both databases, and the `.env` and compose files of all hosts.
2. **CLI host**: pull `privxsshcom/privx-reporter-cli:latest`, run the [installer](DISTRIBUTED.md#install) again with `INSTALL_TYPE=distributed`, then run `post_install --secure`.
3. **Sync Server and UI hosts**: replace the compose file with the one from the new release, add your own changes to it, and set any new variables. Then:

   ```sh
   docker compose -f <compose file> pull
   docker compose -f <compose file> up -d
   ```

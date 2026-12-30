# Python version

The Reporter CLI needs Python 3.13 or newer on the host, both during installation and every time you run a command (`report`, `admin`, `backup`, `create_env`). It uses language features that older versions, such as Python 3.9, do not have, and 3.13 is the oldest version that Reporter supports. The Sync Server and UI are not affected, because their containers include Python.

If the default `python3` is already 3.13 or newer, you do not need this document. Follow the [install guide](README.md) as it is.

## Keep the OS default

Python 3.13 does not have to be the default `python3` of the operating system. On Rocky Linux 9 and RHEL 9 the default is Python 3.9, and OS tools such as `dnf` depend on it. Do not change or remove it. Install Python 3.13 next to it, and let only Reporter use it.

## Installation

### 1 ) Install Python 3.13

Pick one of the options. Option 1 is recommended for production. Use option 2 if EPEL is not allowed on the host.

#### Option 1 — EPEL

On Rocky Linux 9 and RHEL 9, Python 3.13 is available from the [EPEL](https://docs.fedoraproject.org/en-US/epel/getting-started/) repository. Check if EPEL is already enabled:

```sh
dnf repolist | grep epel
```

If the command prints nothing, enable EPEL.

Rocky Linux 9:

```sh
sudo dnf install epel-release
```

RHEL 9:

```sh
sudo subscription-manager repos --enable codeready-builder-for-rhel-9-$(arch)-rpms
sudo dnf install https://dl.fedoraproject.org/pub/epel/epel-release-latest-9.noarch.rpm
```

Then install Python 3.13:

```sh
sudo dnf install python3.13
python3.13 -V   # 3.13.x
python3 -V      # the OS default has not changed
```

#### Option 2 — `uv`

`uv` can download Python 3.13 without root access. Run this as the user that runs the Reporter CLI:

```sh
uv python install 3.13
```

By default, Python is installed in the home directory of that user, so other users on the host may not be able to run the CLI. `dnf` does not update this Python. To get security updates, run `uv python upgrade 3.13`.

### 2 ) Create a virtual environment for Reporter

Follow the [standalone](STANDALONE.md#installation) or [distributed](DISTRIBUTED.md#install) install guide until the `post_install` step. Before that step, run:

```sh
cd /opt/reporter
uv venv --python 3.13 .venv
```

### 3 ) Run `post_install` with the virtual environment

Put the virtual environment first in the `PATH`. This changes the `PATH` for this command only:

```sh
PATH="/opt/reporter/.venv/bin:$PATH" post_install --secure
```

Then continue with the install guide.

## Running the CLI

The CLI commands use `/opt/reporter/.venv` automatically, so they need no extra settings.

## Upgrading

When you [upgrade](UPGRADE.md), run `post_install` as in step 3. If `/opt/reporter/.venv` no longer exists, do step 2 first.

# Put Hyphenated Music Studio on your own domain

The same program, on a server, behind a login. You open `https://your-domain` from any device and sign in with one password. Everyone who has the password shares one library.

**On your own Windows PC, use [OWN-PC.md](OWN-PC.md) instead.** The steps below are for a Linux server, such as a rented one.

You can do both, with two different addresses, such as `music.` and `studio.` your domain. They don't share songs: each has its own library.

## What you need

- **A Linux server with an NVIDIA graphics card.** The models run on that server, so it needs the card: 12 GB of memory for Fast songs, 16 GB for Composer, 24 GB for video. A normal web host or small VPS can't make songs. This can be a rented GPU server, or a PC of your own that stays on.
- **Disk space:** about 60 GB for Fast songs and Voices, or 200 GB and more for every engine.
- **A domain**, with an `A` record pointing to the server's address.
- **Ports 80 and 443 open** to the internet. Nothing else needs to be.
- [Docker](https://docs.docker.com/engine/install/) and the [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html).

## Start it

On the server, in a copy of this repository:

```bash
cd hosting
```
```bash
cp env.example .env
```

Open `.env`, write your domain, and a password of at least 12 characters. Put the password in 'single quotes' if it has a `$`, `#` or space in it. Then:

```bash
docker compose up -d --build
```

Open `https://your-domain`. The security certificate is set up by itself the first time, which can take a minute. Sign in, and install the engines you want from their tabs.

## Looking after it

- **Update:** get the newest code, then run `docker compose up -d --build` again. Songs and engines are kept.
- **Change the password:** edit `.env` and run `docker compose up -d`. Everyone has to sign in again.
- **Back up:** everything is in the Docker volume `hyphenated-music-studio_studio`. `docker compose down` keeps it. Adding `-v` deletes it, songs included.
- **See what's wrong:** `docker compose logs studio web`
- **"Failed to bind host port":** another program, often a web server, already uses port 80 or 443. `sudo ss -ltnp` shows which. Use a server without another website on it, or see "Without Docker" below to put the studio behind the web server you have.

After 8 wrong passwords, an address has to wait up to 15 minutes. A sign-in lasts 30 days.

## Without Docker

```bash
python music_studio.py --set-password
```
```bash
python music_studio.py --domain music.example.com
```

This listens on `127.0.0.1:7870`, for a web server on the same machine that handles HTTPS. That web server has to pass on the `Host` header and add the visitor's address to `X-Forwarded-For`. Caddy does both with `reverse_proxy 127.0.0.1:7870`.

## Before you give other people the password

- They can see, use and delete everything in the library.
- The Composer's model is free for individuals. Offering it to others as a service, or using it as a company, needs a license from its makers. The other engines allow commercial use.

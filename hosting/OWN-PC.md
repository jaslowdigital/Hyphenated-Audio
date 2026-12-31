# Your own domain, from your own Windows PC

The studio runs on your PC, and a free Cloudflare Tunnel connects your domain to it. You don't open any ports on your router, and your home address stays hidden.

It only works while the PC is on and awake: turn off sleep in Windows' power settings.

## What you need

- Hyphenated Music Studio installed, with the engines you want. Try a song first with the normal icon.
- A free [Cloudflare](https://dash.cloudflare.com/sign-up) account with your domain added to it. Adding it means changing the domain's name servers where you bought it. Cloudflare copies most existing records: check that your email and website records came along before you switch.

## Set it up, once

1. Quit the studio if it's open. In the Start menu, open **Hyphenated Music Studio Online**. Enter the address you want, such as `music.example.com`, and choose a password of at least 12 characters. Leave this window open.
2. In the [Cloudflare dashboard](https://dash.cloudflare.com/), go to **Networking > Tunnels** and choose **Create a tunnel**. Pick Windows, then copy the install command it shows into Command Prompt, opened **as administrator**. This keeps the tunnel running after a restart.
3. Open the tunnel's **Routes** tab and choose **Add route > Published application**. Enter the same address as in step 1, with this as the Service URL: `http://127.0.0.1:7870`
4. Open your address on any device and sign in.

## From then on

Open **Hyphenated Music Studio Online** to put it on your domain, and close its window to take it offline. While it's online, the normal icon opens your domain too. It's one library either way.

- **New password:** delete `login.json` in `Music\Hyphenated Music Studio`, then open the Online icon again.
- **Another domain:** delete `domain.txt` in the same folder.
- **"Unknown address":** the address in Cloudflare isn't the one you gave the studio.
- **Uploads:** Cloudflare's free plan refuses files over 100 MB.
- Your traffic passes through Cloudflare, which can technically read it.
- `cloudflared` doesn't update itself on Windows. Install the new version now and then.

Read "Before you give other people the password" in [README.md](README.md) too.

gearless landing page
=====================

Files
-----
index.html           The complete landing page (single file)
gearless-setup.exe   Installer downloaded by the page
serve.cmd            Starts a local web server on port 8000
README.txt           This file

Open directly
-------------
Double-click index.html. The Download button works.

Serve on this PC
----------------
Double-click serve.cmd, then open:
http://localhost:8000

Serve to the same network
-------------------------
1. Run serve.cmd.
2. Find this PC's IPv4 address with: ipconfig
3. On another device, open: http://<this-pc-ip>:8000
4. Allow Python through Windows Firewall on private networks.
   If the Wi-Fi is set to Public, Windows blocks Python inbound.

Rebuild from source
-------------------
cd app\desktop
npm run build:landing

The build replaces this folder with a fresh index.html, copies the
latest installer from release\gearless-setup.exe, and restores these
helper files.

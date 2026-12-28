# STANG KARAOKE — New Year Party 2027

เว็บคาราโอเกะภาษาไทยสำหรับปาร์ตี้: สร้างห้อง, QR เชิญเพื่อน, ส่งลิงก์ YouTube เข้าคิว, ซิงก์สถานะด้วย Server-Sent Events และเล่นผ่าน YouTube IFrame Player API

## Features
- Host creates a room with a password; guest joins with nickname + six-digit PIN.
- Guests submit YouTube watch, youtu.be, shorts, live or embed URLs.
- Live queue updates via SSE; host controls next, remove and clear.
- Responsive host/guest screens, QR invite, no account required.
- No YouTube Data API key. No song search in this MVP.
- SQLite persistence.

## Run locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python app.py
```
Open http://localhost:8080. Create a room, keep its guest PIN visible on the host screen, and scan the QR from a phone on a publicly reachable HTTPS deployment.

## Deploy to Render
1. Push this folder to a GitHub repository.
2. In Render, create a new Blueprint from that repository and apply `render.yaml`.
3. Set `PUBLIC_URL` to the final HTTPS service URL.
4. Confirm the persistent disk is enabled; SQLite data is stored at `/var/data/karaoke.db`.

A public URL cannot be created from this source bundle alone; it requires a hosting account and deployment authorization.

## Important limitations / production checklist
- Browser autoplay policies can prevent playback until the host interacts with the player once. Keep the host screen open and click Play if required.
- Current MVP auto-advances when YouTube reports the video ended. The host's Next button advances the queue. Unavailable/age-restricted/embedding-disabled videos may fail to play; the host should skip them.
- The app intentionally does not call YouTube Data API. It does not fetch authoritative video titles, thumbnails, availability, or duration.
- This is a party MVP, not a hardened multi-tenant service. Before public use with untrusted visitors, add CSRF protection, secure session storage, per-IP rate limits, queue ownership/removal rules, room expiration, stronger admin/guest session separation, and HTTPS.
- Use HTTPS for real public use so cookies are Secure. `PUBLIC_URL` should match the public origin.
- YouTube playback is subject to YouTube's Terms and IFrame API requirements. Do not obscure standard YouTube player controls or branding.

## Credit and license
Original implementation by the project requester/assistant, inspired by the feature concept and user flow of
[WaterMusic by Tonwalter888](https://github.com/Tonwalter888/WaterMusic).

WaterMusic is released under GNU GPL v3. This project is an independent implementation and does not copy its source files. If you later incorporate or modify WaterMusic source code, comply with its GPL-3.0-or-later license and retain required notices.

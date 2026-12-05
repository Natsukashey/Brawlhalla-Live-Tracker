# Archived: Phone companion app (PWA)

Removed from the tracker in **v0.89**. The code is kept here for reference only and is **not** loaded or bundled by the app.

| File | Content |
|---|---|
| `mobile_pwa.html` | The phone web app (PWA) |
| `mobile_sw.js` | Service worker for offline use |
| `server_code.py.txt` | Backend: QR generator, local HTTP server, pairing token, dashboard payload, JS bridge methods |
| `frontend_app.js.txt` | Desktop UI functions for the phone window |
| `frontend_index.html.txt` | Desktop buttons and the phone/QR window |

To bring the feature back, move `mobile_pwa.html` and `mobile_sw.js` back to `app/ui/` and re-insert the code blocks at their original places.

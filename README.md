# Hemant Kumar Strength Club

Run from the workspace in PowerShell with Python 3.10 or later.

```powershell
python gym_studio/app.py
```

Enter a password of at least 12 characters when prompted. Open http://127.0.0.1:8000. The staff desk uses the username **owner** and the password you entered. Set a unique code for each member and enter the final date on which they can attend. To renew a member, enter their existing code and name with a new expiry date. The desk records one visit per member per calendar day using the computer's local time. The dashboard shows membership totals, searchable members, renewal shortcuts, and the latest 100 visits. Restart the server after updating the application. Existing members and visits remain in the same SQLite database.

## Test on your phone

Start the app with `python gym_studio/app.py --host 0.0.0.0`. Connect your phone to the same trusted Wi-Fi as your computer. Run `ipconfig` on Windows and open `http://<computer-Wi-Fi-IPv4>:8000/desk` on your phone. If Windows Firewall prompts you, allow access on the private network. The computer must stay on while the phone connects. This HTTP server is for local prototype testing with sample records. Use HTTPS and production authentication before collecting real member data over the internet.

## Customize

Set `$env:GYM_NAME = 'Your Gym Name'` before launch. To enable the membership enquiry link, set `$env:GYM_WHATSAPP` to the business WhatsApp number, including country code and digits only. The hero uses locally bundled, generated gym artwork and also works without internet access. Replace it with a photo of your gym if you want the site to show your actual space.

The application uses Python and built-in SQLite with no package installation. Records are saved to `gym_studio/gym.sqlite3`. To back up the database, stop the server and copy that file. Use `--db` to run with a separate test database.


## Project structure

- `frontend/` contains the browser JavaScript, theme, icons and hero artwork.
- `backend/server.py` renders pages and handles authenticated requests, member validation, attendance rules and SQLite persistence.
- `app.py` launches both layers through the same local server. The browser submits requests to the Python backend over HTTP.

A single server keeps local installation and phone access simple. The browser and backend can be deployed separately later if hosting or development needs justify the extra setup.

## Staff and members

The staff workspace is at `/desk`. Staff can manage members, renew memberships, see gym-wide attendance, and record visits. For an existing or new member, open **Portal access** from their row and generate an access key. Share it privately with that member. Generating another key invalidates the previous key and signs out the member's current sessions.

Members sign in at `/member` using their code and key. Each member sees their own membership status, expiry, scannable card, and visit history. They cannot see other members' records or record their own attendance.

## Phone camera and biometrics

Staff can manually enter the code shown on a member's card from a phone today. To use the in-page scanner, open the staff workspace on a phone using a trusted HTTPS connection and a browser that provides BarcodeDetector. Select **Scan membership card**, allow camera access, point the camera at the member's barcode, then confirm **Check in**. The scanner also accepts QR codes containing only the member code. It stops after reading a code and does not save photos or video. If the browser only supports QR, enter the printed member code manually unless you already have a QR code for it.

For local HTTPS testing, pass `--tls-cert path-to-cert.pem --tls-key path-to-key.pem` along with `--host 0.0.0.0`. The certificate must match the address you open and be trusted by your phone. An ordinary Wi-Fi HTTP address does not enable the camera.

Phone fingerprint and Face ID attendance are not implemented. A passkey could authenticate a member on their own device via WebAuthn. That verifies control of the account and does not establish that the member is physically at the gym. Staff should still confirm visits.

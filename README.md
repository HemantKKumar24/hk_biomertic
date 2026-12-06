# Hemant Kumar Strength Club

Run from the workspace in PowerShell with Python 3.10 or later.

```powershell
python gym_studio/app.py
```

On first launch with this database, set a password of 12 to 128 characters when prompted. Later launches reuse the stored password. Open http://127.0.0.1:8000. The staff desk uses the username **owner** and the password you entered. Set a unique code for each member and enter the final date on which they can attend. To renew a member, enter their existing code and name with a new expiry date. The desk records one visit per member per calendar day using the computer's local time. The dashboard shows membership totals, searchable members, renewal shortcuts, and the latest 100 visits. Restart the server after updating the application. Existing members and visits remain in the same SQLite database.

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

The staff workspace is at `/desk`. Staff can manage members, renew memberships, see gym-wide attendance, and record visits. For an existing or new member, open **Portal access** from their row and generate an access key. Share it privately with that member. If the member already has a key, create a one-time reset link instead. Share it privately within 30 minutes. Using the link replaces the previous key and ends existing sessions.

Members sign in at `/member` using their code and key. Each member sees their own membership status, expiry, scannable card, and visit history. They cannot see other members' records or record their own attendance.

## Phone camera and biometrics

Staff can manually enter the code shown on a member's card from a phone today. To use the in-page scanner, open the staff workspace on a phone using a trusted HTTPS connection and a browser that provides BarcodeDetector. Select **Scan membership card**, allow camera access, point the camera at the member's barcode, then confirm **Check in**. The scanner also accepts QR codes containing only the member code. It stops after reading a code and does not save photos or video. If the browser only supports QR, enter the printed member code manually unless you already have a QR code for it.

For local HTTPS testing, pass `--tls-cert path-to-cert.pem --tls-key path-to-key.pem` along with `--host 0.0.0.0`. The certificate must match the address you open and be trusted by your phone. An ordinary Wi-Fi HTTP address does not enable the camera.

Phone fingerprint and Face ID attendance are not implemented. A passkey could authenticate a member on their own device via WebAuthn. That verifies control of the account and does not establish that the member is physically at the gym. Staff should still confirm visits.
## Dashboard and public pages

Open Staff and sign in using **owner** and your startup password. Use **Sign out** from the dashboard when finished. Staff and members see seven-day charts scoped to their accounts. The public feature list and roadmap are at /features, and the illustrated walkthrough is at /guide.

## Signup and trial requests

Visitors request membership at /signup or a walkthrough at /demo. Requests appear in the staff inbox at /staff/requests. Staff can mark a demo handled or activate a signup by entering a member code and expiry date. Share the generated access key privately. Approved members can sign in using the email, Indian mobile number or member code plus the key. Existing members can keep using their code and key. The app stores enquiries locally and does not send email automatically.

## Staff password and monthly member keys

The terminal password sets the local staff account named owner. Use at least 12 characters. Use this password on the staff sign-in page; members use their own access keys. The local server prompts once for each database. GYM_OWNER_PASSWORD can supply the initial password from a secret store. It does not override an existing account during normal startup. The owner is the super admin and can create, disable, enable, and reset named admins from Staff accounts. Admins manage gym operations.

Member keys remain unchanged until the member rotates the key or uses a reset link. The dashboard displays the expiry and shows a reminder during the final seven days. A key issued in that window works through the end of the following month. An expired key blocks portal access and invalidates session access. Staff can generate a one-time reset link from Portal access. The app does not email links automatically; share the link privately using a reachable HTTPS address.

## Membership access and payments

The Staff dashboard shows the number of open requests. Open Requests, pick a signup, enter the member code, plan, expiry and payment due date, then choose Activate membership. Share the generated key privately.

Use Manage on a member's row to deactivate an account or update the plan and dates. After confirming payment, enter the new dates and choose Activate or reactivate. Members can access their dashboard and check in through their listed expiry and due dates. Once either date has passed, membership access is blocked automatically. The app records the dates you enter and does not process or verify payments.

If you forget the super admin password, stop the app and run `python .\app.py --reset-owner-password` from this folder. Use the same --db option if you start the app with a custom database. Resetting signs out active owner sessions.

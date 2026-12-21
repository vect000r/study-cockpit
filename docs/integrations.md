# Integrations

Both integrations are optional.

## Google Calendar deadlines

Each user brings their own Google OAuth client, so no shared client or Google review is needed. Plan about 10 minutes.

1. Open https://console.cloud.google.com and create a project.
2. Enable the **Google Calendar API** for it.
3. In **Google Auth Platform**, set the audience to **Personal**. This is a one-time choice.
   Screenshot placeholder: `docs/images/google-audience.png`.
4. Create an OAuth client of type **Desktop app**.
   Screenshot placeholder: `docs/images/google-client.png`.
5. In the app, open **Deadlines**, paste the client id (it ends with `.apps.googleusercontent.com`) and the secret, then press **Connect Google**. Your browser opens Google's consent page.
   Sign in with the Google account that created the client.

The consent screen asks for three scopes. You may untick some; each feature checks its own.

| Scope | Allows |
| --- | --- |
| `calendar.app.created` | the app creates and manages its own "Study" calendar and nothing else |
| `calendar.calendarlist.readonly` | listing your calendars so you can tick which to read |
| `calendar.events.readonly` | reading events of the calendars you ticked |

The app writes only to the "Study" calendar and reads only the calendars you tick. Other calendars' events are never saved to the vault or sent to Claude. **Disconnect Google** revokes the token at Google and deletes it from the keychain. The stored client stays until you replace it.

Errors you may see: `client_user_mismatch` (sign in with the account that created the client), `access_denied`, `invalid_client` and `timeout` (the sign-in page waits 5 minutes).

## GitHub repos

The **Repos** page uses your own `gh` CLI, so the app never sees a GitHub token. Run `gh auth login` once. Link repos you own to a course, and the course Home shows each repo's CI status and its next deadline. The app calls `gh repo list` and the `repos/<name>` API endpoints through `gh`.

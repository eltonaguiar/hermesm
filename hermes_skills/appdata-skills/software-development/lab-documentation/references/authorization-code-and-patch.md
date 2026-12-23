# Authorization Code OAuth flow + PATCH sign-off (ServiceNow ↔ Salesforce)

Companion to the Client-Credentials tables in SKILL.md. Use when the lab uses a **User OAuth entity / Authorization Code** flow: browser sign-in, a `.../oauth_redirect.do` callback in ServiceNow, and the REST Message writes to Salesforce with PATCH.

The failures below are ordered roughly as they surface. Each is a one-line cause + fix; the mechanism clause is what stops the time sink.

## 1. The Salesforce domain must include `.develop.`

OrgFarm / playground orgs resolve at:

```
https://<name>-dev-ed.develop.my.salesforce.com
```

`https://<name>-dev-ed.my.salesforce.com` (no `.develop.`) fails with `DNS_PROBE_FINISHED_NXDOMAIN`. Every URL must use the `.develop.` host — authorize, token, revoke, the REST endpoint, and the OAuth Resource URL.

## 2. `invalid_app_access` / `Invalid null response` — flow or permitted users

- On the External Client App, **Enable Authorization Code and Credentials Flow** must be checked (not just Client Credentials) when using auth-code. Unchecked → ServiceNow's "Get OAuth Token" gives `Invalid null response`.
- Permitted Users on the **Policies** tab: set **All users may self-authorize** (or explicitly admin-approve the integration user). Left on "Admin approved users are pre-authorized" without a profile → `invalid_app_access, user is not admin approved to access this app`.

## 3. `redirect_uri_mismatch`

- Callback URL in the Connected/External Client App must **exactly** equal the ServiceNow redirect: `https://<instance>.service-now.com/oauth_redirect.do` (scheme, host, path, no trailing slash variance).
- Also: do not leave a literal `YOUR_CONSUMER_KEY` placeholder in the authorize URL. A placeholder produces `redirect_uri_mismatch` too, because the client isn't recognised.

## 4. `missing required code challenge`

Salesforce now requires PKCE for the Authorization Code flow. Two options:
- Uncheck **Require Code Challenge for Authorization Code Flow** on the app, OR
- Supply `code_challenge` / `code_challenge_method` parameters.

## 5. `invalid_request, scope parameter not supported`

For the auth-code flow the ServiceNow OAuth provider's **Scope** must be blank, or exactly `api`. Any other/extra scope value → `scope parameter not supported`. (Matches the SKILL.md note that the scope must be a Salesforce-recognised value.)

## 6. Send Credentials differs by flow

- **Client Credentials** → In Request Body (Form URL-Encoded).
- **Authorization Code** → **As Basic Authorization Header** (this was the fix that finally let the token test pass).

## 7. PATCH returns `INVALID_CONTENT_TYPE` / `Unsupported Media Type`

Add an explicit HTTP Header on the REST Message method:

```
Content-Type: application/json
```

Without it Salesforce rejects the PATCH before it reads the body. This is separate from the OAuth token working — the token test can pass while the PATCH still fails on content type.

## 8. External-ID REST URL — no placeholder substitution

To upsert a Case by an external key:

```
/services/data/latest/sobjects/Case/Snow_Sys_Id__c/<value>
```

- The **value** is written literally into the path; `$`/`${field}` inside the URL does not substitute.
- In Salesforce the field (`Snow_Sys_Id__c`) must be created as type **External ID**, and **Unique** for upsert; it then shows "External ID" in the field listing.
- Grounded debug URL for a known record: `/services/data/latest/sobjects/Case/Snow_Sys_Id__c/servicenow` (a GET returns 200 + the Case; a 404 means the external-id value does not match any record).

## 9. Practical test order

The cheap way to isolate flow vs method:
1. "Get OAuth Token" in ServiceNow — proves client/secret/scope/callback/PKCE/self-authorize.
2. Background Script calling `sn_ws.RESTMessageV2` with `setEccParameter('oauth_provider','Salesforce')` — proves the OAuth profile wiring and that the REST Message record name matches.
3. Direct GET of the debug URL in a browser/curl — proves the external-ID record exists and the path is right.
4. PATCH last — if it fails after 1–3 pass, it is almost always the missing `Content-Type` header or a scope/body mismatch.

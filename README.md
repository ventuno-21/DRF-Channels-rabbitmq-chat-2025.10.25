### Part 1 — About SimpleJWT

In SimpleJWT, we can configure in settings.py how long each token type remains valid:  

Access token: a few minutes    
Refresh token: a few days  

When the access token expires, the client can request a new one using the refresh token — no database lookup is required.  

This makes the system stateless, meaning the server does not store any session or token records.  
It only verifies the token’s digital signature to ensure its validity.  

```
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
}
```

✅ Result:  
SimpleJWT is used only for authentication and API access control.  
It does not require a database because each token is self-contained.  

### 🔹 Part 2 — Using PyJWT for Reset or Email Verification

In this case, we use PyJWT only as a secure temporary encoding tool,
not for authentication.  

The purpose of JWT here is simply to send the user a secure link, for example:  

https://example.com/reset-password/?token=<JWT_ENCODED_STRING>  


When the user clicks the link, the server decodes the JWT and checks:  
Whether it has expired (exp claim)  
Whether the user exists (user_id claim)  
If valid → allow password reset or account verification  
This JWT is never used for login or authorization.  
It’s just a temporary secure token for one-time actions such as:  

Password reset  
Email verification  
Account invitation  
  
## 🔹 Difference Between SimpleJWT and PyJWT (for Reset/Verify Links)

| Feature | **SimpleJWT** | **PyJWT (for Reset/Verify)** |
|----------|---------------|------------------------------|
| **Purpose** | User authentication | Generate secure temporary link |
| **Database Storage** | ❌ Not required | ❌ Usually not, unless revocation is needed |
| **State** | Stateless | Stateless |
| **Lifetime** | Configurable Access/Refresh tokens | Short-lived (e.g., 15 min – 1 hr) |
| **Usage in Authorization Header** | ✅ Yes (`Bearer <token>`) | ❌ No, used in URLs |
| **Common Use Case** | Login / Refresh / API access | Verify email / Reset password / Invitation link |

---

### 🔹 Summary

- **SimpleJWT** is designed for **API authentication**, providing Access and Refresh tokens.  
  It’s **stateless** and doesn’t store tokens in the database.  

- **PyJWT** is used for generating **secure temporary tokens** for actions like  
  *password reset*, *email verification*, or *user invitations*.  
  These tokens are embedded in **URLs**, not headers, and expire quickly.



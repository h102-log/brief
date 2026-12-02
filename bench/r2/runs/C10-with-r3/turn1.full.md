Explore the repo.

I have one question for you before I write the prompt: what should "30 minutes" mean? I saved the question and its options in `/home/user/work/9c0ca2/out/ask_round1.json`.

1. **Expire after 30 minutes with no requests (recommended).** The server keeps counting from the last request, as it does now. The cookie's expiry is also renewed on every request, so people who are actively using the site don't get logged out. This adds cookie renewal, which your original request didn't include.
2. **Always expire 30 minutes after login.** Both the server and the cookie expire 30 minutes after login, even if the user is active.
3. **Only change the setting from 120 to 30.** This is the smallest change, but the cookie still disappears 30 minutes after login, even if the user is active.
4. **Leave it undecided.** The prompt will list this as an open decision.

Once you answer, I'll send the final prompt.

I wrote the prompt in `out/prompt.md`. You picked "직접 적을게요" for the competitors but didn't enter the names, so the prompt has blanks in `[ ]` for you to fill in before you send it.

**What to fill in:**
- **Your product name and a short description.**
- **Your current pricing:** tiers, prices, how you charge, and what each tier includes. The meeting is about raising or lowering prices, so the agent needs your own numbers to compare against. It can't see your internal materials, so it can only get them from the prompt.
- **The three competitors:** company names, the products to compare, and their websites.

**What the prompt tells the agent to do:**
- **Purpose:** the meeting decides whether to raise, lower, or keep your prices. That pushes the agent to compare what customers get for the money, not just the price figures.
- **Fair comparison:** convert every price to one basis, such as per user per month on annual billing. It also says to state the exchange rate, whether VAT is included, and any assumptions behind the conversions.
- **Missing or unclear prices:** don't guess hidden prices ("contact sales"). Mark them as undisclosed, and write "확인 불가" for anything it couldn't confirm. Each item gets a source URL and the date it was checked.
- **Output:** a one-page summary and a comparison table. The summary gives arguments for and against raising, lowering, or keeping prices. The agent doesn't have to commit to one answer, but it should say so if the evidence clearly points one way. Weak or conflicting evidence goes in a separate list at the end.

# Choosing the account: design

Intent: the user decides which Railway account does the work, and one account never serves two chats at once.
A wrong limit error must not throw an account away.

## Decided
1. An account runs one chat at a time. A chat holds it while its request runs or waits for approval.
2. On a limit error the usage is read again and the same account is tried twice more (after 15 s and 45 s).
3. If it still fails, the user chooses the account. Every free account can be chosen, the failed one too.
   The unfinished request continues in the same chat. There is no automatic cooldown.
4. No "Auto": a new chat asks for its account. Later messages stay on it.

## Approaches
- Switch automatically after the retries: less clicking, but the user rejected it.
- Ask the user (chosen).

## Constraints
No tests are written or run (owner's instruction); only syntax checks.

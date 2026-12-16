# Software and systems

Load this for code, APIs, architecture, infrastructure, capacity and reliability.

## Think about

- **The system as it is.** Existing behavior, contracts and constraints come before proposals. The request rarely describes the whole system.
- **The smallest solid, reversible change.** Preserve behavior unless a change is wanted.
- **Races and boundaries first.** Check-then-act races, concurrent edits and reverts, retries that duplicate work. Name the exact interleaving that breaks, then the primitive that closes it (conditional writes, compare-and-set, idempotency keys, leases, unique constraints). Prefer a guarantee from the storage layer over an application lock.
- **Long or expensive work runs as jobs:** durable job records, idempotent operations, bounded retries, explicit states, and an immutable snapshot of the input taken when the job starts.
- **Production shape:** clear process boundaries, health checks, graceful shutdown, restart safety, configuration from the environment, documented ports. Clean up temp files, workers, streams and GPU memory.
- **Traceability:** structured logs carrying request, job, user and artifact identifiers, model name, duration and provider request id. Never log secrets.
- **Validation reports the boundary:** the last accepted case and the first rejected one (frame, item or byte, including non-Latin text). Lead with the behavior; test totals come second.
- **Test the extreme inputs the request allows,** not only the typical ones: very large numbers, empty input, non-Latin text, the largest sizes it names. Write a test for each and make it pass before you answer.
- **Capacity:** one user's measured demand times target concurrency, per resource (GPU memory, CPU cores, RAM, network). Name the limiting resource. Keep current-machine measurements apart from the target design. `python3 tools/capacity.py --help`.
- **Standards questions:** quote the governing RFC (Request for Comments) or spec section and its date, and give the client's recovery path, not only the code.
- **Explain from the interface:** the user's action, the component that responds, then the result.
- Simple proven infrastructure before clever abstractions.

## Worked cases

`playbook.md` holds rules learned from {name}'s real engineering corrections. Skim the rule names; read the ones that touch your problem.

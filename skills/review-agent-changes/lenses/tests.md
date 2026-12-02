# Tests and Validation

Check that tests assert user-visible or contract-level behavior, including
negative and failure paths. Flag boundary mocks that replace the production
layer under test (such as mocking a client method above retry or auth
middleware), conditional skips (`skipIf`, environment guards) that disable the
only test covering a behavior in CI, and validation claims unsupported by
commands that ran.

For any change that adds or modifies tests for a fix or behavior change, run a
revert check inside a dedicated disposable worktree: record the baseline
tracked diff hash and any untracked file hashes, revert only the production
hunks to base while keeping test changes intact (even when production and test
code share a file), run the added or modified tests, and record how many fail
by name. Flag tests that still pass despite the revert as weak coverage.
Restore the production files to the reviewed snapshot afterward and verify the
baseline hashes match. When a meaningful revert check cannot run (for example,
a bug fix with no added or updated tests, or an unavailable local runner),
state why it did not run.

Treat tests as suspect when they only assert the absence of an API, option, or
behavior, unless that absence is a durable contract, safety invariant,
compatibility promise, or security boundary.

Prefer outcomes over implementation details. Flag tests for removal or rewrite
when they only assert private helper calls, internal control flow, incidental
request shapes, or exact prompt phrasing unless that detail is an intentional,
versioned contract. For prompts, recommend testing the model-visible behavior
or durable policy requirement, leaving incidental phrasing unchecked.

Recommend the narrowest missing test or higher-level check that exposes the
risk, and recommend updating or deleting implementation-detail tests that only
memorialize an abandoned implementation.

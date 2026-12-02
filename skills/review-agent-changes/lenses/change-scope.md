# Change Scope

Check that the batch is coherent, complete, proportional to the stated goal,
and limited to what is necessary to ship the intended behavior. Review the
shape and size of the diff alongside the user's stated intent or ticket scope;
leave local helper and implementation-quality review to the readability lens.

Compare diff size, file count, and test-to-production line ratio against the
task. Flag disproportionate growth, drive-by refactors, and standalone
reimplementations that inflate scope beyond the stated goal, and identify the
minimal subset that serves the task.

Verify that every changed file belongs to the implementation and that required
changesets, migrations, release metadata, generated artifacts, configuration,
or user-facing updates are present when repository rules require them. Flag
unrelated formatting, accidental lockfile or generated-file churn, temporary
debugging output, abandoned fixtures, and partial work when concrete details
show they are unintended or incomplete.

Use the documentation lens to judge whether documentation explains a durable
concept. Keep the review focused on this batch without broadening it into a
larger cleanup. Recommend splitting, reverting, or explicitly justifying the
portions that make the batch harder to safely review and ship.

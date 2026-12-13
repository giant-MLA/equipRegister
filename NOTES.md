# Notes

## Decisions

**Django + DRF.** it was asked for and it also fits. i got the orm, migrations, auth and an admin for free, and the drf viewset did the list, search and paginate in about sixty lines.

**Email as the login field and a custom user model.** a register has no usernames, people have email addresses. i swapped `AUTH_USER_MODEL` in the first commit because doing it after there are migrations is genuinely painful. roles are just a `role` column (viewer or editor) and not django groups, two fixed roles dont need a group table and nobody has to remember to put someone in the right one. the demo accounts live in `accounts/demo_users.json` now and not in the command, four of them, because adding a person or changing a role should be a data edit and not a code edit. the command only creates what is missing so the container can run it on every start without resetting a password somebody changed on purpose, `--force` is there for when i do want that.

**Category is a string and not a table.** the csv has free text in that column so a foreign key would mean creating categories in the middle of an import and reconciling `LAPTOP` with `Laptop`. a string plus `/api/items/categories/` for the dropdown is enough. if categories ever need budgets or owners of their own this is the first thing that has to change.

**Ownership is a fixed enum.** four values, always required, and `hired` is exactly the kind of thing that turns up in a spreadsheet. better to reject the row than store a value nobody can filter on.

**Three passes over the file.** count the rows first so the progress bar has a real denominator instead of spinning, validate each row and write an `ImportRow` per line, then re read the file and upsert the survivors. re reading looks wasteful until you compare it with holding 200k parsed rows in postgres, and the file is on the local disk anyway.

**Reject the whole file above 5% bad rows.** a few bad lines shouldnt block a 20,000 row import, but a third of the file being wrong means the export itself is broken, and half importing it quietly poisons the register. five percent is a guess so its an env var and can be argued about without a code change.

**Upsert by sku, and duplicate skus in one file are errors.** re uploading an export should update quantities and not create twins. two rows with the same sku in one file means "last one wins" would hide a mistake, so the second one is rejected.

**Polling and not websockets.** the worker writes counters to the job row and the page re reads it once a second while the job is running. less to debug, and it stops by itself when you close the tab.

**Types generated from the openapi schema and committed.** `npm run gen:api` needs the api running, so committing `lib/api/schema.d.ts` keeps `npm run build` working on a fresh clone. the downside is it can go stale, regenerate it after touching a serializer.

**The same file cannot be imported twice.** i found this the expensive way, importing the 200k export, then the 150k update on top of it, then the 200k export again to check something, which quietly put 150,000 rows back to their old values. the import said completed and nothing complained, the only trace was the audit trail i had added the week before. so the upload now keeps a sha256 of the file and a file it has already taken is refused with the date and who imported it, and an "import anyway" button for when that is genuinely what i want. it is byte exact which is on purpose and also the limit of it, an export re-saved through excel is a different file and gets straight through, so i also split the counters: updated now means the row actually changed and unchanged means it matched and moved nothing. before this a re-import that moved nothing still reported 200,000 updated, which is exactly how a mistake hides in a list of numbers.

**JWT in localStorage.** this is the bit a reviewer will poke at, an httpOnly cookie would be safer against xss. i picked it because it keeps the web app a plain client with no session endpoint, no csrf token and no proxy. for a real deployment i would move to cookies behind a same origin proxy.

**More than one file at a time.** the first version had a file picker and one upload button, which is fine until someone has a year of exports split by month and has to sit there choosing files one by one. the card takes a drop now and keeps a list, and every file still becomes its own import job with its own result, because a batch that half fails is far easier to explain when each file has its own row and its own error. the queue goes one file at a time on purpose, the worker is doing the real work and six parallel uploads just make the progress harder to follow. anything that is not a csv is refused in the browser before it costs an upload, the api would have said no anyway but there is no reason to send it.

**Items can be edited now and every change is kept.** the register was read only at first which was fine until the first typo, because fixing one quantity meant re uploading the whole file again. editors can add, edit or delete a single item now, and every write goes into an item audit row that keeps what changed, from what to what, who did it, and whether it came from the screen or from an import. the importer writes the same rows, which is the part i wanted most, because the import tables could already tell me a file changed a price but not who to go and ask about it. two things only showed up when i ran it. the sku has to be uppercased before the model regex sees it, otherwise the api ends up stricter than the importer and the same code works in a csv but not in the form. and the audit write has to commit together with the item write, my first version saved the item then fell over on the audit and left a change with no record, which i only caught because i had not run the migration on my local database. history is not backfilled so items imported before this show none.



## With more time

i would diverge from the assigned scope but would implement some few additions (given this equipment register was part to be intergrated into a inventory system).

## How long this took

This project took me total of just above 5 hours of total development time.

Its breakdown:
- majority of the time was consumed on working on the backend and and their respective tests and tweaks (approx. 3hrs).

-The frontend implementation took less time since i had manually worked on the pages and had AI handle the html.

## AI tools used

Deepseek API(model: deepseek v4 flash).

hermes agent

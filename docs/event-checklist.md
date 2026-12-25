# Event-day checklist

**Day before**
- [ ] Check remaining free quota (Container Apps vCPU-seconds, Neon CU-hours).
- [ ] Full rehearsal with real devices on the venue Wi-Fi.
- [ ] Set real `TOKEN_SECRET` and `ADMIN_PASSWORD` as Container App secrets.
- [ ] Freeze deployments: no new revisions until the event is over.
- [ ] Azure budget alert is on.

**One hour before**
- [ ] Set min replicas to 1 (max stays 1).
- [ ] Open `/health`, then log in to `/admin` to wake the database.
- [ ] Create the room, test joining from a phone.

**During**
- [ ] Watch "Online now" in the admin page, and Container Apps CPU/memory.
- [ ] If a student's browser dies: reopening the page rejoins with the same roll number and restores the state.

**After**
- [ ] Download the CSV from the admin page.
- [ ] Set min replicas back to 0.

# Recipe — Medium.com (blog)

**Status:** Selenium playbook + Remote Screen (your Medium account)  
**Type:** Blog Posting  
**Start:** https://medium.com/new-story  
**Why not like Rentry:** Medium needs **your login**; no free public publish API for Agent 2.

## Flow

1. Open `/new-story` (redirects to sign-in if logged out).  
2. **You** log in on Remote Screen with your Medium account.  
3. Agent tries to fill title + body + Backlink URL.  
4. **You** click Publish → leave public story URL open → **Done**.  
5. Agent verifies `<a href>` to Backlink → saves Live URL.

## CSV

`dashboard/data/samples/medium-only.csv`

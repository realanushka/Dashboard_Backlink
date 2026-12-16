# Recipe — Hashnode.com (blog)

**Status:** Selenium playbook + Remote Screen (account signup / login)  
**Type:** Blog Posting  
**Start:** https://hashnode.com/draft  
**Signup:** https://hashnode.com/onboard  

## Flow

1. Open draft (redirects to login/onboard if logged out).  
2. **You** create or log in to Hashnode on Remote Screen.  
3. Create a blog if onboard asks.  
4. Write title + body with Backlink URL → **Publish**.  
5. Leave public URL open (`*.hashnode.dev/…`) → **Done**.  
6. Agent verifies `<a href>` to Backlink → saves Live URL.

## CSV

`dashboard/data/samples/hashnode-only.csv`

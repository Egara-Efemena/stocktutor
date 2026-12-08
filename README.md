# StockTutor: AI-Based Intelligent Tutoring System for Stock Market Education

Prototype for the project *Design and Development of an AI-Based Intelligent Tutoring System for Stock Market Education
Using Automated Quiz Generation and Personalized Feedback*. For education only. It gives no investment advice.

## Run it
```
pip install -r requirements.txt
export ITS_SECRET="a-long-random-string"
export ITS_ADMIN_EMAIL="you@example.com"        # creates the administrator account on first start
export ITS_ADMIN_PASSWORD="a-strong-password"
# optional, enables on-demand question generation with a hosted LLM:
export LLM_API_KEY="your-key"
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000 . Interactive API docs are at /docs. Run the tests with `python -m pytest`.
On Windows use `set` instead of `export`. Delete `its.db` to reset all data.

## What it does
- **Learner:** register (with consent), read lessons, practise adaptive quizzes, get explained feedback and a next-step
  recommendation, view progress, ask the lessons a question, delete their account and data.
- **Administrator:** add and approve lesson passages, review flagged questions (restore or retire), view a usage report.
- **Quiz engine:** bank-first. If the stored bank has no unseen question at the learner's level and an LLM key is set, a question
  is generated from approved passages, checked by the validator (structure, one correct answer, misconception labels,
  verbatim supporting quote, advice filter, duplicate check) and by a second LLM grounding check, then stored.
- **Learner model:** Bayesian Knowledge Tracing (app/bkt.py). Difficulty: below 0.40 easy, up to 0.75 medium, above that hard.

## Structure
app/ (main.py routes, bkt.py, validator.py, recommender.py, quiz_generator.py, retrieval.py, llm.py, feedback.py,
content.py seed lessons and questions, db.py, auth.py) | static/ web interface | tests/ automated tests.

## Differences from the report design (update Chapters 3 and 4, or tell your supervisor)
- The interface is plain HTML and JavaScript served by FastAPI, not Streamlit.
- Retrieval uses TF-IDF similarity, not sentence-transformer embeddings with FAISS. retrieval.retrieve() is the swap point.
- Duplicate detection uses word overlap (Jaccard), not embedding similarity.
- Tokens are HMAC-signed with an expiry, not a JWT library. Passwords use bcrypt.

## Before real use
- The seed lessons and 36 questions are DRAFT content. A finance subject expert must review and approve them.
- Set a strong ITS_SECRET, serve over HTTPS, and add rate limiting on /login.
- The LLM path has been tested with a simulated model only. Test it with your own key and review the questions it produces.

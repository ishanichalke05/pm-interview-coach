"""
question_bank.py - the built-in, tagged question bank, and the logic that picks the next question.

Every question has tags: type (what is being tested), difficulty (which level it suits), style (what kind of company
asks it) and focus (the skills it exercises most). The picker uses them to choose a question at your level, aimed at
your weakest skill, and not one you did recently.

All companies, numbers and facts are made up for practice. Zesty is a made-up food delivery app and Finora is a
made-up digital lender. You can add your own questions on the Configure page; they are mixed in with these.
"""
import hashlib
import random

ZESTY = ("Zesty is a made-up food delivery app, used here for practice only. Scope: Mumbai, Delhi NCR, Bengaluru, "
         "Hyderabad, Chennai and Pune.")
FINORA = ("Finora is a made-up digital lending app, used here for practice only. It offers small personal loans "
          "(Rs 10,000 to Rs 2,00,000) to salaried and self-employed people in India.")
STORY = ("No product background is needed. The candidate speaks from their own experience. Ask about their specific "
         "role, what they did, the outcome and what they learned. Do not invent facts about their story.")

BANK = [
    # ---------------- Product design ----------------
    {"type": "Product design", "difficulty": "Beginner", "style": "Big tech", "focus": ["clarifies", "user_insight"],
     "question": "Zesty customers often reorder the same meals. Improve the reordering experience.",
     "context": ZESTY + "\n- About 55 percent of orders come from users who have ordered from the same restaurant before.\n"
                "- Reordering today means opening the app, finding the restaurant, and re-adding items by hand. There is an 'Orders' tab with past orders but no one-tap reorder.\n"
                "- Typical reorderers: office workers at lunch, families on weekends. About 70 percent order on mobile data.\n"
                "Share facts only when the candidate asks.",
     "key_points": ["Asks who reorders and when before designing", "Names real friction: finding the restaurant, re-adding items, changed prices or unavailable items",
                    "Picks one idea, such as a one-tap reorder with a price and availability check", "Defines a success metric such as time to order or reorder rate",
                    "Notes a risk, such as reordering something that is no longer available"]},
    {"type": "Product design", "difficulty": "Intermediate", "style": "Big tech", "focus": ["user_insight", "prioritisation"],
     "question": "Design a feature to help customers who order food for a group, like a family or an office team, on Zesty.",
     "context": ZESTY + "\n- About 3 million monthly active users in these cities. The average user orders 3 times a month.\n"
                "- Peak times: lunch 12 to 2 pm and dinner 8 to 10 pm. Weekends are about 30 percent busier.\n"
                "- Average order value Rs 380, average delivery time 32 minutes, average delivery fee Rs 29.\n"
                "- Group orders (3 or more people, one delivery) are about 8 percent of orders but about 20 percent of order value. Today one person adds everyone's items and pays for everything.\n"
                "- UPI is the most used payment method, then cards. Splitting a bill is not supported today.\n- Competitors offer only a basic shared cart.\n"
                "Share these facts only when the candidate asks, one or two at a time.",
     "key_points": ["Clarifies who orders for groups and why (family, office, friends) before designing", "Names real pain points: collecting orders, splitting payment, one delivery fee, dietary preferences",
                    "Prioritises one or two ideas, for example a shared cart with per-person items and a split bill", "Defines success metrics such as share of group orders, repeat group orders, shared-cart completion rate",
                    "Names risks and trade-offs: complexity, coordination, payment fraud"]},
    {"type": "Product design", "difficulty": "Advanced", "style": "Fintech", "focus": ["user_insight", "tradeoffs", "business"],
     "question": "Design a way for first-time borrowers on Finora to understand and feel in control of their loan repayments.",
     "context": FINORA + "\n- About 40 percent of customers are first-time borrowers. Their most common calls to support are about the due date, the total amount payable and what happens if they miss a payment.\n"
                "- Repayment is monthly by auto-debit from a bank account. About 12 percent of first-time borrowers miss their first payment, mostly because the account balance is short on the debit date.\n"
                "- Finora earns a small fee on late payments, and a late payment also raises the risk of default.\n- Regulation requires clear disclosure of total cost and fees.\n"
                "Share facts only when the candidate asks. If asked something not listed, say it is not known.",
     "key_points": ["Separates what first-time borrowers need to understand from what they are afraid of", "Chooses a specific segment or moment, such as the days before the first debit",
                    "Weighs customer interest against the late-fee revenue and says so openly", "Considers a nudge, a flexible date, or a balance alert, with a v1",
                    "Defines a metric such as first-payment on-time rate with guardrails such as complaints and opt-outs", "Names regulatory and trust risks"]},
    {"type": "Product design", "difficulty": "Advanced", "style": "AI", "focus": ["user_insight", "tradeoffs", "metrics"],
     "question": "Design an AI assistant that helps Zesty's customer support agents resolve order complaints faster.",
     "context": ZESTY + "\n- About 2,000 support agents. The average complaint takes 9 minutes to resolve and about 15 percent are reopened.\n"
                "- Common complaints: missing items, late delivery, wrong order, refunds. Agents use a ticket tool, the order record and a policy handbook of about 300 pages.\n"
                "- Agents say they spend the most time finding the right policy and writing a reply. Policy changes about twice a month.\n- A wrong refund costs money, and a wrong promise damages trust.\n"
                "Share facts only when the candidate asks.",
     "key_points": ["Starts with the agent's workflow and where time actually goes", "Chooses a narrow v1, such as suggested policy and a draft reply that a human approves",
                    "Thinks about wrong answers: grounding in the handbook, a human in the loop, spend limits", "Defines how to measure quality: resolution time, reopen rate, agent acceptance of suggestions, plus a review sample",
                    "Raises how the assistant stays current when policy changes"]},
    # ---------------- Product strategy ----------------
    {"type": "Product strategy", "difficulty": "Intermediate", "style": "Big tech", "focus": ["business", "prioritisation"],
     "question": "Zesty is thinking about launching grocery delivery inside the same app. Should it? How would you decide?",
     "context": ZESTY + "\n- Assets: about 40,000 restaurant partners, about 60,000 riders, 3 million monthly active users. No dark stores or grocery supply chain today.\n"
                "- Market: two competitors already deliver groceries in 10 to 15 minutes in these cities using dark stores.\n"
                "- Economics (rough): average grocery order about Rs 600 with thin margins. A dark store costs real money to set up and needs high daily orders to break even.\n"
                "- Leadership wants a clear go or no-go direction and a sensible first step, not a full plan.\nShare facts only when the candidate asks.",
     "key_points": ["Frames the decision: is the market attractive, can Zesty win, does the economics work", "Identifies customer needs and who in the current base would buy groceries from Zesty",
                    "Assesses competitors and Zesty's right to win (rider network, user base, habit)", "Looks at economics: dark store cost, margins, break-even volumes",
                    "Recommends a phased pilot with success and stop criteria"]},
    {"type": "Product strategy", "difficulty": "Beginner", "style": "Startup", "focus": ["business", "structure"],
     "question": "Should Zesty add a wallet so customers can store money in the app?",
     "context": ZESTY + "\n- Today customers pay by UPI (most), cards or cash on delivery. About 4 percent of orders fail at payment.\n"
                "- Each UPI or card payment costs Zesty about 1 percent in fees. A wallet balance would avoid those fees on orders paid from it.\n"
                "- Two competitors already have wallets with cashback offers. Wallet rules are regulated and need a licence or a partner bank.\n- Leadership wants a recommendation with reasons.\nShare facts only when the candidate asks.",
     "key_points": ["Defines why Zesty would want a wallet: fees, payment failures, loyalty, cash flow", "Considers the customer's reason to load money, and what the cashback costs",
                    "Mentions regulation and partner options", "Makes a clear recommendation, such as partnering first", "Says what result would change the decision"]},
    {"type": "Product strategy", "difficulty": "Advanced", "style": "Fintech", "focus": ["business", "tradeoffs", "prioritisation"],
     "question": "Finora wants to grow faster. Should it start lending to gig workers with irregular income?",
     "context": FINORA + "\n- Today Finora lends mainly to salaried customers. Default rate on salaried loans is about 3 percent.\n"
                "- Gig workers are a large and underserved market. Finora has little data on them; early tests suggest default rates could be 2 to 3 times higher without new signals.\n"
                "- Finora's funding partners care about default rates and set limits on the risk they accept.\n- Two competitors already serve gig workers with small, short loans and weekly repayments.\n"
                "- Leadership wants a go, no-go or phased recommendation and the signal that would change the call.\nShare facts only when the candidate asks.",
     "key_points": ["Frames growth against risk: market size, ability to price risk, funding limits", "Looks at the data gap and what signals could close it (platform earnings data, repayment history)",
                    "Assesses competitor posture and Finora's right to win", "Recommends a small, capped pilot with weekly repayments and clear stop criteria",
                    "Names the strongest counter-argument and the signal that would change the decision"]},
    # ---------------- Metrics and execution ----------------
    {"type": "Metrics and execution", "difficulty": "Beginner", "style": "Big tech", "focus": ["metrics", "clarifies"],
     "question": "How would you measure the success of Zesty's group ordering feature?",
     "context": ZESTY + " Group ordering lets several people add items to one shared cart. It launched last month.\n"
                "- Goal: more repeat group orders and a better experience for the person who organises.\n- About 8 percent of orders are group orders today.\n- Support gets complaints about split payments.\nShare facts only when the candidate asks.",
     "key_points": ["Starts with the goal and who the feature is for", "Picks one main metric, such as weekly repeat group orders, and says why", "Adds supporting metrics (adoption, completion rate) and guardrails (delivery time, complaints, cancellations)",
                    "Knows where the metric could mislead", "Says how to read results over a sensible time window"]},
    {"type": "Metrics and execution", "difficulty": "Intermediate", "style": "Big tech", "focus": ["metrics", "prioritisation", "clarifies"],
     "question": "Zesty's order completion rate dropped 6 percent week over week in Bengaluru. How would you investigate?",
     "context": ZESTY + " Order completion rate = orders delivered divided by orders placed.\nReveal these facts only when the candidate asks the relevant question, one at a time:\n"
                "- Data checks: dashboards and tracking are working. No pipeline issues.\n- The drop began on Tuesday and is gradual, not a cliff.\n- Platform: iOS is stable. Android dropped. Android app version 5.12 was released on Monday.\n"
                "- Time of day: the drop is concentrated in dinner hours.\n- Payments: payment failures are up on one UPI provider, mostly on Android.\n- Restaurants and riders: partner cancellations and rider supply look normal.\n"
                "- External: weather is normal and competitor offers are unchanged.\nNever volunteer these. If asked about something not listed, say it looks normal.",
     "key_points": ["Checks data quality before chasing causes", "Defines the metric and scopes the drop (when, where, who)", "Separates internal causes from external ones",
                    "Segments by platform, time, area and user type, and walks the order funnel", "Forms hypotheses, proposes a quick mitigation such as a rollback, and a follow-up plan"]},
    {"type": "Metrics and execution", "difficulty": "Advanced", "style": "Fintech", "focus": ["tradeoffs", "metrics"],
     "question": "Finora changed its credit rules and loan approvals are up 18 percent, but early defaults look higher. Do you keep the change?",
     "context": FINORA + "\n- The change was released 6 weeks ago to all new applicants. Approvals rose from 52 to 61 percent. Disbursed volume is up 22 percent.\n"
                "- Early default means missing the first payment by 30 days. For loans from before the change, 4.1 percent. For loans after the change, 5.6 percent so far, but most of these loans have only had one payment due.\n"
                "- Self-employed applicants make up most of the new approvals. Their early default rate is 8 percent.\n- The funding partner's limit on early defaults is 6 percent for the whole book.\n"
                "Share a fact only when the candidate asks for that specific cut. If asked something not listed, say it is not available yet.",
     "key_points": ["Does not decide on the headline: asks about the cohort, time window and how comparable the two groups are", "Notices the data is immature (one payment due) and says what would firm it up",
                    "Splits by segment and sees the self-employed concentration", "Weighs growth against risk and the partner limit, and proposes a staged option: keep for salaried, limit for self-employed, watch cohorts",
                    "Names guardrails and the threshold that would trigger a rollback"]},
    {"type": "Metrics and execution", "difficulty": "Advanced", "style": "AI", "focus": ["metrics", "tradeoffs", "structure"],
     "question": "Zesty is launching an AI chat assistant for customers. What would you measure, and what would stop the launch?",
     "context": ZESTY + "\n- The assistant answers order status, refund and menu questions in chat. It currently handles about 60 percent of test conversations without a human.\n"
                "- In testing, about 4 percent of answers were wrong, and about 1 percent were wrong in a way that would cost money (for example a wrong refund promise).\n- Average response time is 3 seconds. Each AI conversation costs about Rs 2; a human conversation costs about Rs 25.\n"
                "Share facts only when the candidate asks.",
     "key_points": ["Defines what a good conversation is: resolved, correct and the customer is not worse off", "Chooses a primary metric, such as resolved without escalation and without a repeat contact, and does not rely on containment alone",
                    "Sets guardrails: wrong answers, costly errors, escalation experience, satisfaction", "Describes how quality is measured: a test set, sampled human review, and a failure taxonomy",
                    "Gives a staged rollout with stop thresholds, and a human fallback"]},
    # ---------------- Behavioral ----------------
    {"type": "Behavioral", "difficulty": "Beginner", "style": "Big tech", "focus": ["evidence", "structure"],
     "question": "Tell me about a time something you worked on did not go as planned.",
     "context": STORY,
     "key_points": ["A specific situation with real stakes", "Clear about their own part in what went wrong", "What they did to recover", "A result, and a concrete thing they now do differently"]},
    {"type": "Behavioral", "difficulty": "Intermediate", "style": "Big tech", "focus": ["ownership", "tradeoffs"],
     "question": "Tell me about a time you disagreed with a stakeholder on a product decision.",
     "context": STORY,
     "key_points": ["Gives a specific situation with real stakes", "Is clear about their own actions, not only the team's", "Shows how they used evidence or empathy to resolve the disagreement", "States the outcome and a lesson learned"]},
    {"type": "Behavioral", "difficulty": "Intermediate", "style": "Startup", "focus": ["ownership", "evidence"],
     "question": "Tell me about a time you got something done that needed people who did not report to you.",
     "context": STORY,
     "key_points": ["Understood what each person cared about", "Built support without using authority", "Handled a moment of resistance", "A measurable result and what they learned about influencing"]},
    {"type": "Behavioral", "difficulty": "Advanced", "style": "Fintech", "focus": ["tradeoffs", "evidence"],
     "question": "Tell me about a decision you made with incomplete data, where the risk of being wrong was real.",
     "context": STORY,
     "key_points": ["Said what was unknown and how they judged the risk", "Considered alternatives and why they rejected them", "Set a way to detect being wrong early", "Owned the outcome, good or bad, and says what they would change"]},
    # ---------------- Estimation ----------------
    {"type": "Estimation", "difficulty": "Beginner", "style": "Big tech", "focus": ["metrics", "structure"],
     "question": "Estimate how many Zesty deliveries are made in Mumbai on a typical day.",
     "context": ZESTY + "\n- Do not volunteer numbers. If the candidate asks for a figure that is a reasonable assumption, let them make it themselves. You may confirm: Mumbai has roughly 20 million people, about 1 in 8 of them has used a food delivery app in the last month.\n"
                "- If the candidate asks what counts as a delivery: one order delivered to one address.",
     "key_points": ["Defines what is counted and for which day", "Breaks it into users x frequency, or by meal times", "States assumptions plainly and rounds the numbers", "Sanity-checks the result against something known", "Says which assumption matters most"]},
    {"type": "Estimation", "difficulty": "Intermediate", "style": "Startup", "focus": ["metrics", "tradeoffs"],
     "question": "How many riders does Zesty need on the road in Bengaluru at the dinner peak?",
     "context": ZESTY + "\n- Do not volunteer numbers. You may confirm if asked: dinner peak is 8 to 10 pm; a rider completes about 2 deliveries an hour at peak; Bengaluru has roughly 25,000 orders over the two-hour peak window on a normal day.\n"
                "- If asked about weekends or rain, say demand rises about 30 percent on weekends, and rain cuts rider speed by about a third.",
     "key_points": ["Defines peak, area and what a rider can do per hour", "Calculates orders per hour divided by deliveries per rider per hour", "Adds a buffer for variability and not all riders being active",
                    "Sanity-checks the number", "Says what changes the answer most, such as rain or weekends"]},
]


def _qid(q):
    return hashlib.sha1((q["type"] + "|" + q["question"]).encode("utf-8")).hexdigest()[:10]


def pool(cfg):
    """Your own questions (from the config), then the built-in bank unless switched off. Each has an id."""
    out, seen = [], set()
    for q in cfg.get("questions", []):
        q = dict(q, source="yours")
        q["id"] = _qid(q)
        if q["id"] not in seen:
            seen.add(q["id"]); out.append(q)
    if cfg.get("use_builtin_bank", True):
        for q in BANK:
            q = dict(q, source="bank")
            q["id"] = _qid(q)
            if q["id"] not in seen:
                seen.add(q["id"]); out.append(q)
    for q in out:                                  # fill tags a user's own question may not have
        q.setdefault("difficulty", ""); q.setdefault("style", ""); q.setdefault("focus", [])
    return out


def find(questions, qid):
    return next((q for q in questions if q["id"] == qid), None)


def choose(questions, level=None, want_type=None, focus_skill=None, recent_ids=(), rng=random):
    """Pick the next question. Prefers: your level, the question type you asked for, your weakest skill, not seen lately."""
    if not questions:
        return None
    cands = [q for q in questions if not want_type or want_type == "Any" or q["type"] == want_type] or questions
    order = {"Beginner": 0, "Intermediate": 1, "Advanced": 2}

    def score(q):
        s = rng.random()                                   # tie-break and variety
        if level and q["difficulty"] in order:
            s += {0: 3.0, 1: 1.0}.get(abs(order[q["difficulty"]] - order[level]), -1.0)
        if focus_skill and focus_skill in q["focus"]:
            s += 2.5
        if q["id"] in recent_ids:
            s -= 6.0
        return s
    return max(cands, key=score)

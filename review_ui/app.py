# Streamlit Review Queue UI
import streamlit as st
import requests
import pandas as pd
from datetime import datetime
from typing import Dict, Any, List

# Page config
st.set_page_config(
    page_title="Support Triage Review Queue",
    page_icon="🎫",
    layout="wide",
    initial_sidebar_state="expanded",
)

API_BASE = "http://api:8000"  # Docker service name


@st.cache_data(ttl=30)
def fetch_queue_stats() -> Dict[str, Any]:
    try:
        resp = requests.get(f"{API_BASE}/review/queue/stats", timeout=5)
        return resp.json() if resp.status_code == 200 else {}
    except Exception as e:
        st.error(f"Failed to fetch stats: {e}")
        return {}


@st.cache_data(ttl=10)
def fetch_review_queue(status: str = None, limit: int = 50) -> List[Dict]:
    try:
        params = {"limit": limit}
        if status:
            params["status"] = status
        resp = requests.get(f"{API_BASE}/review/queue", params=params, timeout=10)
        return resp.json() if resp.status_code == 200 else []
    except Exception as e:
        st.error(f"Failed to fetch queue: {e}")
        return []


@st.cache_data(ttl=10)
def fetch_ticket_details(ticket_id: str) -> Dict:
    try:
        resp = requests.get(f"{API_BASE}/review/ticket/{ticket_id}", timeout=10)
        return resp.json() if resp.status_code == 200 else {}
    except Exception as e:
        st.error(f"Failed to fetch ticket: {e}")
        return {}


def claim_item(queue_id: int, reviewer_id: str) -> bool:
    try:
        resp = requests.post(f"{API_BASE}/review/queue/{queue_id}/claim", json={"reviewer_id": reviewer_id}, timeout=5)
        return resp.status_code == 200
    except Exception as e:
        st.error(f"Failed to claim: {e}")
        return False


def resolve_item(queue_id: int, action: str, reviewer_id: str, corrected: Dict = None) -> bool:
    try:
        payload = {"action": action, "reviewer_id": reviewer_id}
        if corrected:
            payload["corrected_classification"] = corrected
        resp = requests.post(f"{API_BASE}/review/queue/{queue_id}/resolve", json=payload, timeout=5)
        return resp.status_code == 200
    except Exception as e:
        st.error(f"Failed to resolve: {e}")
        return False


# Sidebar
st.sidebar.title("🎫 Triage Review Queue")
st.sidebar.caption("Human-in-the-loop for low-confidence classifications")

# Reviewer identity
reviewer_id = st.sidebar.text_input("Your Name/ID", value="reviewer_1", key="reviewer_id")

# Filters
st.sidebar.divider()
status_filter = st.sidebar.selectbox("Status", ["All", "pending", "in_review"], index=0)
limit = st.sidebar.slider("Max Items", 10, 200, 50)

# Stats
stats = fetch_queue_stats()
if stats:
    col1, col2, col3, col4 = st.sidebar.columns(4)
    col1.metric("Pending", stats.get("pending", 0))
    col2.metric("In Review", stats.get("in_review", 0))
    col3.metric("Resolved", stats.get("resolved", 0))
    col4.metric("Total", stats.get("total", 0))

st.sidebar.divider()
if st.sidebar.button("🔄 Refresh Queue", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

# Main content
st.title("Support Ticket Review Queue")

# Fetch queue
status_param = None if status_filter == "All" else status_filter
queue_items = fetch_review_queue(status=status_param, limit=limit)

if not queue_items:
    st.info("🎉 No items in review queue!")
    st.stop()

# Display queue as table
st.subheader(f"Queue ({len(queue_items)} items)")

# Prepare dataframe for display
df_data = []
for item in queue_items:
    cls = item.get("classification", {})
    df_data.append({
        "ID": item["id"],
        "Ticket": item["ticket_id"],
        "Type": cls.get("ticket_type", "?"),
        "Urgency": cls.get("urgency", "?"),
        "Area": cls.get("product_area", "?"),
        "Confidence": f"{cls.get('confidence', 0):.0%}",
        "Team": cls.get("suggested_team", "?"),
        "Status": item["status"],
        "Priority": item["priority"],
        "Created": item["created_at"][:19].replace("T", " "),
    })

df = pd.DataFrame(df_data)

# Color code urgency
def urgency_color(val):
    colors = {
        "critical": "background-color: #fee2e2; color: #991b1b",
        "high": "background-color: #ffedd5; color: #9a3412",
        "medium": "background-color: #fef9c3; color: #854d0e",
        "low": "background-color: #dcfce7; color: #166534",
    }
    return colors.get(val, "")

styled_df = df.style.applymap(urgency_color, subset=["Urgency"])
st.dataframe(styled_df, use_container_width=True, hide_index=True)

# Detail view
st.divider()
st.subheader("Ticket Detail")

selected_ticket_id = st.selectbox(
    "Select ticket to review",
    options=[item["ticket_id"] for item in queue_items],
    format_func=lambda x: f"{x} ({next((i for i in queue_items if i['ticket_id']==x), {}).get('classification',{}).get('ticket_type','')})",
)

if selected_ticket_id:
    # Find queue item
    queue_item = next((i for i in queue_items if i["ticket_id"] == selected_ticket_id), None)
    if not queue_item:
        st.error("Item not found")
        st.stop()

    # Fetch full details
    details = fetch_ticket_details(selected_ticket_id)
    ticket = details.get("ticket", {})
    classification = details.get("classification", {})
    review_queue = details.get("review_queue", {})

    # Ticket info
    col1, col2 = st.columns([2, 1])

    with col1:
        st.markdown(f"### {ticket.get('subject', 'No subject')}")
        st.caption(f"Ticket ID: {ticket.get('ticket_id')} | Source: {ticket.get('source')} | From: {ticket.get('user_email')}")
        st.markdown("**Body:**")
        st.text_area("", ticket.get('body', ''), height=200, disabled=True, label_visibility="collapsed")

        if ticket.get('metadata'):
            with st.expander("Metadata"):
                st.json(ticket['metadata'])

    with col2:
        st.markdown("### Classification")
        cls = classification

        # Display classification fields
        c1, c2 = st.columns(2)
        c1.metric("Type", cls.get('ticket_type', '?').upper())
        c2.metric("Urgency", cls.get('urgency', '?').upper())

        c1, c2 = st.columns(2)
        c1.metric("Product Area", cls.get('product_area', '?'))
        c2.metric("Confidence", f"{cls.get('confidence', 0):.0%}")

        st.metric("Suggested Team", cls.get('suggested_team', '?'))
        st.metric("Auto-routable", "✅ Yes" if cls.get('auto_routable') else "❌ No")

        if cls.get('reasoning'):
            st.caption(f"Reasoning: {cls['reasoning']}")

        # Entities
        entities = cls.get('entities', {})
        if any(entities.values()):
            with st.expander("Extracted Entities"):
                st.json(entities)

        # KB Suggestions
        kb = cls.get('kb_suggestions', [])
        if kb:
            with st.expander(f"KB Suggestions ({len(kb)})"):
                for s in kb:
                    st.markdown(f"**{s['title']}** ({s['relevance']:.0%})")
                    if s.get('snippet'):
                        st.caption(s['snippet'][:200])

    # Review actions
    st.divider()
    st.markdown("### Review Action")

    current_status = review_queue.get('status', 'pending') if review_queue else 'pending'
    queue_id = review_queue.get('id') if review_queue else queue_item.get('id')

    if current_status == 'pending':
        if st.button("👀 Claim for Review", type="primary", use_container_width=True):
            if claim_item(queue_id, reviewer_id):
                st.success("Claimed! Refresh to see details.")
                st.cache_data.clear()
                st.rerun()

    elif current_status == 'in_review':
        if review_queue.get('assigned_to') == reviewer_id:
            st.success(f"✅ Claimed by you ({reviewer_id})")

            action = st.radio(
                "Decision",
                ["agree", "correct"],
                format_func=lambda x: "✅ Agree with classification" if x == "agree" else "✏️ Correct classification",
                horizontal=True,
            )

            corrected = None
            if action == "correct":
                with st.form("correction_form"):
                    st.markdown("**Corrected Classification**")
                    cc1, cc2 = st.columns(2)
                    new_type = cc1.selectbox("Type", ["bug", "billing", "feature_request", "question", "other"],
                                            index=["bug", "billing", "feature_request", "question", "other"].index(cls.get('ticket_type', 'bug')))
                    new_urgency = cc2.selectbox("Urgency", ["low", "medium", "high", "critical"],
                                               index=["low", "medium", "high", "critical"].index(cls.get('urgency', 'medium')))
                    new_area = cc1.selectbox("Product Area", [
                        "authentication", "billing", "dashboards", "integrations",
                        "notifications", "reporting", "api", "mobile", "settings",
                        "onboarding", "performance", "other"
                    ], index=[
                        "authentication", "billing", "dashboards", "integrations",
                        "notifications", "reporting", "api", "mobile", "settings",
                        "onboarding", "performance", "other"
                    ].index(cls.get('product_area', 'other')))
                    new_confidence = cc2.slider("Confidence", 0.0, 1.0, cls.get('confidence', 0.85), 0.05)
                    new_team = cc1.text_input("Suggested Team", cls.get('suggested_team', 'support'))

                    submitted = st.form_submit_button("Submit Correction", type="primary")
                    if submitted:
                        corrected = {
                            "ticket_type": new_type,
                            "urgency": new_urgency,
                            "product_area": new_area,
                            "confidence": new_confidence,
                            "entities": cls.get('entities', {}),
                            "kb_suggestions": cls.get('kb_suggestions', []),
                            "suggested_team": new_team,
                            "auto_routable": new_confidence >= 0.85,
                            "model_used": cls.get('model_used', ''),
                            "processed_at": datetime.utcnow().isoformat(),
                        }

            if st.button("Submit Review", type="primary", use_container_width=True, disabled=(action=="correct" and not corrected)):
                if resolve_item(queue_id, action, reviewer_id, corrected):
                    st.success("Review submitted! Queue updated.")
                    st.cache_data.clear()
                    st.rerun()
        else:
            st.warning(f"🔒 Currently being reviewed by {review_queue.get('assigned_to')}")

    elif current_status == 'resolved':
        st.success(f"✅ Resolved by {review_queue.get('assigned_to', 'unknown')}")
        if review_queue.get('resolved_at'):
            st.caption(f"Resolved at: {review_queue['resolved_at'][:19].replace('T', ' ')}")

    # Auto-refresh
    if st.checkbox("Auto-refresh (10s)", value=False):
        import time
        time.sleep(10)
        st.rerun()
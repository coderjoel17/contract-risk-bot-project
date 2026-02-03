import streamlit as st
import pdfplumber
import docx2txt
import time
import json
import os
import re
import openai

# ---------- CONFIG ----------
st.set_page_config(page_title="Contract Risk Bot", layout="wide")

# IMPORTANT: read key from environment ONLY
openai.api_key = os.getenv("OPENAI_API_KEY")

def explain_clause_with_llm(clause):
    prompt = f"""
    You are a legal assistant for Indian SMEs.
    Explain this clause in simple business English.
    Assign a risk level: Low / Medium / High.
    Give one short negotiation suggestion.

    Format your answer like this:
    EXPLANATION:
    RISK:
    SUGGESTION:

    Clause: {clause}
    """

    response = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    return response.choices[0].message.content


# ---------- CONFIG ----------
st.set_page_config(page_title="Contract Risk Bot", layout="wide")

st.title("📄 Contract Analysis & Risk Assessment Bot (v3)")
st.write("""
Upload a contract. The system will:
• Extract text  
• Split clauses  
• Identify key details  
• Explain clauses in plain English  
• Assign risk levels  
• Generate a downloadable report  
""")

# ==========================================================
# 1) TEXT EXTRACTION
# ==========================================================

def extract_text(file):
    if file.type == "application/pdf":
        with pdfplumber.open(file) as pdf:
            text = "\n\n".join(
                page.extract_text() or "" for page in pdf.pages
            )
        return text

    elif file.type in [
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    ]:
        return docx2txt.process(file)

    else:
        return file.getvalue().decode("utf-8")

# ==========================================================
# 2) CLAUSE SPLITTING
# ==========================================================

def split_clauses(text):
    lines = [l.strip() for l in text.split("\n") if l.strip()]
    clauses = []
    buffer = []

    for line in lines:
        if line[:2].strip().isdigit() and buffer:
            clauses.append(" ".join(buffer))
            buffer = [line]
        else:
            buffer.append(line)

    if buffer:
        clauses.append(" ".join(buffer))

    return clauses

# ==========================================================
# 3) KEY EXTRACTION (LIGHTWEIGHT NLP)
# ==========================================================

def extract_parties(text):
    patterns = [
        r"This Agreement is between (.+?) and (.+?)",
        r"Between (.+?) and (.+?)"
    ]
    for p in patterns:
        match = re.search(p, text, re.I)
        if match:
            return [match.group(1).strip(), match.group(2).strip()]
    return ["Not detected automatically"]

def extract_dates(text):
    dates = re.findall(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", text)
    return dates if dates else ["Not detected"]

def extract_money(text):
    amounts = re.findall(r"(Rs\.?\s?\d[\d,]*)", text)
    return amounts if amounts else ["Not detected"]

# ==========================================================
# 4) GPT-4 CLAUSE ANALYSIS
# ==========================================================

def explain_clause_with_llm(clause):
    prompt = f"""
    You are a legal assistant for Indian SMEs.
    Explain this clause in simple business English.
    Assign a risk level: Low / Medium / High.
    Give one short negotiation suggestion.

    Format your answer like this:
    EXPLANATION:
    RISK:
    SUGGESTION:

    Clause: {clause}
    """

    response = openai.ChatCompletion.create(
        model="gpt-4",
        messages=[{"role": "user", "content": prompt}],
        temperature=0
    )
    return response.choices[0].message.content

# ==========================================================
# 5) COMPOSITE RISK SCORE
# ==========================================================

def compute_contract_risk(analyses):
    high = sum(1 for a in analyses if "HIGH" in a.upper())
    medium = sum(1 for a in analyses if "MEDIUM" in a.upper())

    if high >= 2:
        return "HIGH"
    elif high == 1 or medium >= 2:
        return "MEDIUM"
    else:
        return "LOW"

# ==========================================================
# 6) STREAMLIT UI
# ==========================================================

uploaded = st.file_uploader(
    "Upload contract (PDF, DOCX, or TXT)",
    type=["pdf", "docx", "txt"]
)

if uploaded:
    st.success(f"Uploaded: {uploaded.name}")

    text = extract_text(uploaded)

    st.subheader("📌 Auto-Extracted Key Details")
    st.write("**Parties:**", extract_parties(text))
    st.write("**Dates Found:**", extract_dates(text))
    st.write("**Financial Amounts:**", extract_money(text))

    st.subheader("📜 Extracted Text (first 5000 chars)")
    st.code(text[:5000])

    clauses = split_clauses(text)

    st.subheader(f"📑 Detected Clauses: {len(clauses)}")

    analyses = []
    detailed_results = []

    for i, c in enumerate(clauses[:15]):  # limit for speed
        with st.expander(f"Clause {i+1}"):
            st.write(c)

            if st.button(f"Analyze Clause {i+1}", key=f"btn_{i}"):
                analysis = explain_clause_with_llm(c)
                st.markdown("### 🤖 AI Explanation")
                st.write(analysis)

                analyses.append(analysis)
                detailed_results.append({
                    "clause": c,
                    "analysis": analysis
                })

    # ---- Overall risk ----
    if analyses:
        overall_risk = compute_contract_risk(analyses)
        st.subheader("⚠️ Overall Contract Risk")
        st.write(f"**{overall_risk}**")

    # ---- Save downloadable report ----
    os.makedirs("audits", exist_ok=True)

    report = {
        "filename": uploaded.name,
        "timestamp": time.time(),
        "parties": extract_parties(text),
        "dates": extract_dates(text),
        "amounts": extract_money(text),
        "overall_risk": compute_contract_risk(analyses) if analyses else "Not analyzed",
        "clause_analyses": detailed_results
    }

    report_path = f"audits/{uploaded.name}_report.json"

    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    st.download_button(
        "📥 Download Legal Review Report (JSON)",
        data=json.dumps(report, indent=2),
        file_name=f"{uploaded.name}_report.json",
        mime="application/json"
    )

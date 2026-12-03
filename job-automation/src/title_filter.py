"""Job-title filter for ./jobs fetch — AI/ML/DS/GenAI/FDE roles.
Audited 2026-12-02 against 25,819 US postings (3-day window). keep(title) -> 1 (core), 2 (generic presales, skim), None.
"""
import re
INCLUDE = [
 # core AI/ML/GenAI
 "AI","A.I.","Artificial Intelligence","LLM","LLMs","GenAI","Gen AI","Generative","Applied AI",
 "Machine Learning","ML","MLE","MLOps","LLMOps","NLP","Deep Learning","Computer Vision","Perception",
 "Reinforcement Learning","RL","Inference","Post-Training","Post Training","Pre-Training","Pretraining",
 "Foundation Model","Foundation Models","Language Model","Language Models","Multimodal","Evals",
 "Recommender","Recommendation","Recommendations","Ranking","Relevance","Personalization",
 "Agent","Agents","Agentic","RAG","Prompt",
 "Information Extraction","Document AI","Document Intelligence","Document Understanding",
 # healthcare data roles (kept even without an AI word in the title)
 "Clinical Data Engineer","Health Data Engineer","Healthcare Data Engineer","Clinical Data Engineering",
 # data science / research
 "Data Scientist","Data Science","Decision Scientist","Research Scientist","Research Engineer",
 "Applied Scientist","Applied Research","Member of Technical Staff",
 # FDE / customer-facing technical
 "Forward Deployed","Forward-Deployed","Forward Deployment","FDE","Deployment Engineer","Deployment Strategist",
 "Technical Deployment","Customer Engineer","Field Engineer","Solutions Engineer","Solution Engineer",
 "Solutions Architect","Solution Architect","AI Consultant","Sales Engineer","Founding Engineer",
]
_inc = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(re.escape(k) for k in sorted(INCLUDE, key=len, reverse=True)) + r")(?![A-Za-z0-9])", re.I)
# Strong AI signal — used to rescue ambiguous terms
_ai = re.compile(r"\b(ai|a\.i\.|ml|llms?|genai|gen ai|machine learning|agentic|agents?|deep learning|nlp|"
                 r"computer vision|data scien\w*|generative|inference|rag)\b", re.I)
_tech = re.compile(r"\b(engineer\w*|scientist|developer|architect|research\w*|strategist|technical staff|builder|programmer|sdet|systems|models?|optimization|architecture)\b", re.I)
_consultant = re.compile(r"\bconsultants?\b", re.I)
# Always drop (word-boundary, not substring — so 'Salesforce' / 'Content Understanding' survive)
HARD_EXCLUDE = re.compile(r"\b(manager|director|head of|vice president|vp|chief|ceo|cfo|cto|president|"
    r"account executive|account manager|sales (rep|representative|agent|executive|development)|telesales|"
    r"recruit\w*|sourcer|attorney|counsel|lawyer|paralegal|designer|"
    r"intern|internship|co-?op|new grad|fellows?|fellowship|apprentice|"
    r"real estate|front desk|call center|concierge|"
    r"purchasing|insurance|leasing|travel agent|protective|executive protection|fraud agent|"
    r"nurse|technician|cashier|patient care|"
    r"ai train(ing|er)|for ai evaluation|task writing|rubrics expert|"
    r"marketer|product marketing|people analytics|growth lead|compliance analyst|governance analyst|hvac|vrf)\b", re.I)
def keep(title):
    t = (title or "").strip()
    m = _inc.findall(t)
    if not m: return None
    if HARD_EXCLUDE.search(t): return None
    terms = {x.lower() for x in m}
    if re.search(r"\bcustomer (support|service|experience|care)\b", t, re.I) and not _tech.search(t): return None
    if terms <= {"sales engineer"} and not _ai.search(t): return None
    # ambiguous-only matches need extra signal
    if terms <= {"agent","agents"} and not _tech.search(t): return None
    if terms <= {"field engineer"} and not _ai.search(t): return None
    if not _tech.search(t) and not (_consultant.search(t) and _ai.search(t)) \
            and not re.search(r"\b(ml|ai|llm|machine learning)\b.*\b(lead|ops)\b", t, re.I):
        return None  # e.g. 'AI Strategist'? -> handled by _tech; drops 'AI Growth Lead', 'Buying AI Analyst'
    # tier 2 = generic presales/field role with no AI signal (skim, don't auto-apply)
    generic = re.search(r"solutions? (engineer|architect)|sales engineer|customer engineer|field engineer|founding engineer|member of technical staff", t, re.I)
    return 2 if generic and not _ai.search(t) else 1

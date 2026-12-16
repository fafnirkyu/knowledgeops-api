import os

import requests
import streamlit as st

api_url = os.getenv("KNOWLEDGEOPS_API_URL", "http://127.0.0.1:8000")

st.title("KnowledgeOps")

try:
    response = requests.get(f"{api_url}/health", timeout=5)
    response.raise_for_status()
except requests.RequestException:
    st.error("API health check failed. Check that FastAPI is running.")
else:
    st.success("API connected.")
try:
    response = requests.get(f"{api_url}/workspaces", timeout=5)
    response.raise_for_status()
    workspaces = response.json()
except requests.RequestException:
    st.error("Could not load workspaces. Check that the API is running.")
    st.stop()

if not workspaces:
    st.info("Create a workspace in Swagger or Postman to continue.")
    st.stop()

selected_workspace = st.selectbox(
    "Workspace",
    options=workspaces,
    format_func=lambda workspace: workspace["name"],
)

workspace_id = selected_workspace["id"]
st.caption(f"Workspace ID: {workspace_id}")

st.subheader("Upload a PDF")
pdf_file = st.file_uploader("Choose a PDF", type="pdf")
upload_clicked = st.button("Upload PDF", disabled=pdf_file is None)

document_key = f"uploaded_document_{workspace_id}"

if upload_clicked and pdf_file is not None:
    try:
        response = requests.post(
            f"{api_url}/workspaces/{workspace_id}/documents/upload",
            files={
                "file": (pdf_file.name, pdf_file.getvalue(), "application/pdf"),
            },
            timeout=30,
        )
        response.raise_for_status()
        document = response.json()
    except requests.RequestException as error:
        st.error(f"Upload failed: {error}")
    else:
        st.session_state[document_key] = document["id"]
        st.success("PDF accepted for background processing.")
document_id = st.session_state.get(document_key)
if document_id:
    st.caption(f"Last uploaded document ID: {document_id}")

    status_key = f"document_status_{document_id}"

    if st.button("Check status"):
        try:
            response = requests.get(
                f"{api_url}/documents/{document_id}",
                timeout=5,
            )
            response.raise_for_status()
            result = response.json()
        except requests.RequestException as error:
            st.error(f"Could not check status: {error}")
        else:
            st.session_state[status_key] = {
                "status": result["status"],
                "processing_error": result.get("processing_error"),
            }

    result = st.session_state.get(status_key, {"status": "pending"})
    status = result["status"]

    if status == "ready":
        st.success("Document ready")
    elif status == "failed":
        st.error(result.get("processing_error") or "Document processing failed.")
    else:
        st.info(f"Document status: {status}")
    if status == "ready":
        st.subheader("Ask a question")
        question = st.text_input("Question").strip()
        answer_key = f"answer_{document_id}"

        if st.button("Ask", disabled=not question):
            try:
                with st.spinner("Generating an answer. The first request may take a few minutes."):
                    response = requests.post(
                        f"{api_url}/workspaces/{workspace_id}/answer",
                        json={"query": question, "limit": 3},
                        timeout=(5, 600),
                    )
                    response.raise_for_status()
                    answer = response.json()
            except requests.RequestException as error:
                st.error(f"Could not get an answer: {error}")
            else:
                st.session_state[answer_key] = (question, answer)

        saved_answer = st.session_state.get(answer_key)
        if saved_answer and saved_answer[0] == question:
            answer = saved_answer[1]

            if answer["insufficient_context"]:
                st.info(answer["answer"])
            else:
                st.write(answer["answer"])
                for citation in answer["citations"]:
                    with st.expander(f"Source {citation['source_id']}"):
                        st.caption(f"Document ID: {citation['document_id']}")
                        st.text(citation["content"])
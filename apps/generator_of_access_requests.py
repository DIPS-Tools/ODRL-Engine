
from pathlib import Path
import sys
import tempfile
import os
import pandas as pd
import json
from datetime import datetime, date

# ---------------------------------------------------------
# Add project root to Python path
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


import streamlit as st

from common.streamlit_style import apply_style

import rdf_utils
import SotW_generator

def json_serializer(obj):

    if isinstance(obj, (pd.Timestamp, datetime, date)):
        return obj.isoformat()

    raise TypeError(
        f"Object of type {type(obj).__name__} "
        "is not JSON serializable"
    )

# ---------------------------------------------------------
# Page configuration
# ---------------------------------------------------------

st.set_page_config(
    page_title="Access Request Generator",
    layout="wide"
)

apply_style()


# ---------------------------------------------------------
# Supported RDF formats
# ---------------------------------------------------------

RDF_FORMATS = [
    "ttl",
    "json",
    "jsonld",
    "rdf",
    "xml",
    "nt",
    "nq",
    "trig",
    "trix",
]


# ---------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------

if "policy_text" not in st.session_state:
    st.session_state.policy_text = ""

if "policy_suffix" not in st.session_state:
    st.session_state.policy_suffix = ".ttl"

if "policy_upload_id" not in st.session_state:
    st.session_state.policy_upload_id = None

if "loaded_policy_graph" not in st.session_state:
    st.session_state.loaded_policy_graph = None

if "generated_request" not in st.session_state:
    st.session_state.generated_request = None

if "generated_validity" not in st.session_state:
    st.session_state.generated_validity = None

if "generated_filename" not in st.session_state:
    st.session_state.generated_filename = None


# ---------------------------------------------------------
# Helper functions
# ---------------------------------------------------------

def load_policy_from_file(file_path):

    graph = rdf_utils.load(file_path)[0]

    return graph


def load_policy_from_text(policy_text):

    """
    Save pasted RDF content to a temporary file.

    The RDF syntax is detected automatically by rdf_utils.load().
    No RDF serialization selection is required.
    """

    tmp_path = None

    try:

        with tempfile.NamedTemporaryFile(
            mode="w",
            suffix=".ttl",
            encoding="utf-8",
            delete=False
        ) as tmp:

            tmp.write(policy_text)
            tmp_path = tmp.name

        graph = rdf_utils.load(tmp_path)[0]

        return graph

    finally:

        if tmp_path and os.path.exists(tmp_path):
            os.remove(tmp_path)


# ---------------------------------------------------------
# App
# ---------------------------------------------------------

def main():

    st.title(
        "Access Request Generator"
    )

    st.write(
        """
        Upload an ODRL policy file or paste an RDF policy definition
        to generate an access request.

        You can specify whether the generated request should be
        accepted or rejected by the policy, as well as the chance
        that optional features are left empty.

        RDF serialization formats are detected automatically.
        """
    )


    # -----------------------------------------------------
    # 1. Policy input
    # -----------------------------------------------------

    st.header(
        "1. Input ODRL Policy"
    )

    uploaded_policy = st.file_uploader(
        "Upload ODRL Policy",
        type=RDF_FORMATS,
        key="policy_upload"
    )

    # -----------------------------------------------------
    # Handle uploaded policy
    # -----------------------------------------------------

    if uploaded_policy is not None:

        if uploaded_policy.file_id != st.session_state.policy_upload_id:

            st.session_state.policy_upload_id = (
                uploaded_policy.file_id
            )

            st.session_state.policy_text = (
                uploaded_policy.getvalue().decode("utf-8")
            )

            st.session_state.policy_suffix = (
                Path(uploaded_policy.name).suffix.lower()
            )

            st.session_state.loaded_policy_graph = None

            st.session_state.generated_request = None

            st.rerun()


    # -----------------------------------------------------
    # Policy text area
    # -----------------------------------------------------

    policy_text = st.text_area(
        "Policy RDF Content",
        height=350,
        key="policy_text",
        placeholder="""
Paste your ODRL policy here...

Example (Turtle):

@prefix odrl: <http://www.w3.org/ns/odrl/2/> .

<https://example.com/policy/1>
    a odrl:Set .
        """
    )


    # -----------------------------------------------------
    # Load pasted or uploaded policy
    # -----------------------------------------------------

    if st.button(
        "Load Policy",
        use_container_width=True
    ):

        if not policy_text.strip():

            st.session_state.loaded_policy_graph = None

            st.warning(
                "Please upload or paste an ODRL policy first."
            )

        else:

            try:

                if uploaded_policy is not None:

                    # Use the original uploaded file extension.
                    # This preserves formats such as JSON-LD,
                    # RDF/XML, N-Triples, and TriG.

                    tmp_path = None

                    try:

                        with tempfile.NamedTemporaryFile(
                            suffix=st.session_state.policy_suffix,
                            delete=False
                        ) as tmp:

                            tmp.write(
                                uploaded_policy.getvalue()
                            )

                            tmp_path = tmp.name

                        graph = load_policy_from_file(
                            tmp_path
                        )

                    finally:

                        if tmp_path and os.path.exists(tmp_path):
                            os.remove(tmp_path)

                else:

                    # Automatically detect the serialization
                    # from the pasted RDF content.

                    graph = load_policy_from_text(
                        policy_text
                    )

                st.session_state.loaded_policy_graph = graph

                # Clear previous results when a new policy is loaded.
                st.session_state.generated_request = None
                st.session_state.generated_validity = None
                st.session_state.generated_filename = None

                st.success(
                    "ODRL policy loaded successfully!"
                )

                st.info(
                    f"Policy contains {len(graph)} RDF triples."
                )

            except Exception as e:

                st.session_state.loaded_policy_graph = None

                st.error(
                    f"Could not load policy: {e}"
                )


    # -----------------------------------------------------
    # Display policy status
    # -----------------------------------------------------

    graph = st.session_state.loaded_policy_graph

    if graph is not None:

        st.success(
            "A policy is loaded and ready for access request generation."
        )


    # -----------------------------------------------------
    # 2. Generation parameters
    # -----------------------------------------------------

    st.header(
        "2. Generation Parameters"
    )

    valid = st.checkbox(
        "Compliant",
        value=True,
        help=(
            "If selected, the generated access request should "
            "be accepted by the policy. Otherwise, it should "
            "be rejected."
        )
    )

    chance_feature_empty = st.number_input(
        "Chance Feature Empty (0-1):",
        min_value=0.0,
        max_value=1.0,
        value=0.5,
        step=0.05
    )

    json_filename = st.text_input(
        "JSON Output Filename:",
        value="request.json"
    )

    # Ensure JSON extension
    if json_filename and not json_filename.lower().endswith(".json"):

        json_filename += ".json"


    # -----------------------------------------------------
    # 3. Generate access request
    # -----------------------------------------------------

    st.header(
        "3. Generate Access Request"
    )

    if st.button(
        "Generate Access Request",
        type="primary",
        use_container_width=True
    ):

        if graph is None:

            st.warning(
                "Please load an ODRL policy first."
            )

        else:

            try:

                with st.spinner(
                    "Generating access request..."
                ):

                    access_request, validity_achieved = (
                        SotW_generator
                        .generate_dictionary_access_request_from_policies(
                            graph,
                            valid=valid,
                            chance_feature_empty=chance_feature_empty
                        )
                    )

                st.session_state.generated_request = (
                    access_request
                )

                st.session_state.generated_validity = (
                    validity_achieved
                )

                st.session_state.generated_filename = (
                    json_filename
                )

                st.success(
                    "Access request generated successfully!"
                )

            except Exception as e:

                st.session_state.generated_request = None

                st.session_state.generated_validity = None

                st.error(
                    f"Generation failed: {e}"
                )


    # -----------------------------------------------------
    # 4. Generated access request
    # -----------------------------------------------------

    if st.session_state.generated_request is not None:

        st.header(
            "4. Generated Access Request"
        )

        access_request = (
            st.session_state.generated_request
        )

        json_data = json.dumps(
            access_request,
            indent=4,
            ensure_ascii=False,
            default=json_serializer
        ).encode("utf-8")

        validity_achieved = (
            st.session_state.generated_validity
        )

        st.write(
            "The generated access request:"
        )


        # -------------------------------------------------
        # Acceptance / rejection status
        # -------------------------------------------------

        if validity_achieved:

            if valid:

                st.success(
                    "ACCEPTED - The generated access request "
                    "is compliant with the policy."
                )

            else:

                st.error(
                    "REJECTED - The generated access request "
                    "is non-compliant with the policy."
                )

        else:

            generated_status = (
                "rejected" if valid else "accepted"
            )

            st.warning(
                "Could not generate an access request with "
                "the requested acceptance status within the "
                "available attempts. "
                f"The generated request may be {generated_status}."
            )


        # -------------------------------------------------
        # JSON preview
        # -------------------------------------------------

        st.subheader(
            "Access Request JSON"
        )

        st.code(
            json_data.decode("utf-8"),
            language="json"
        )


        # -------------------------------------------------
        # 5. Download access request
        # -------------------------------------------------

        st.header(
            "5. Download Access Request"
        )



        st.download_button(
            label="⬇️ Download Access Request JSON",
            data=json_data,
            file_name=st.session_state.generated_filename,
            mime="application/json",
            use_container_width=True
        )


# ---------------------------------------------------------
# Run app
# ---------------------------------------------------------

if __name__ == "__main__":

    main()

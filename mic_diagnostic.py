import streamlit as st
from streamlit_webrtc import webrtc_streamer, WebRtcMode

st.title("Microphone Component Test")

ctx = webrtc_streamer(
    key="mic-diagnostic",
    mode=WebRtcMode.SENDONLY,
    media_stream_constraints={
        "audio": True,
        "video": False,
    },
)

st.write("Microphone active:", ctx.state.playing)
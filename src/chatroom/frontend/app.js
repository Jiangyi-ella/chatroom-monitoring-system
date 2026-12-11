// file: chatroom/frontend/main.js  或你当前这份前端脚本文件

const state = {
    username: "",
    room: "monitor-room",
    socket: null,
    mediaRecorder: null,
    chunks: [],
};

const joinForm = document.querySelector("#join-form");
const usernameInput = document.querySelector("#username");
const roomInput = document.querySelector("#room");
const roomTitle = document.querySelector("#room-title");
const connectionState = document.querySelector("#connection-state");
const onlineCount = document.querySelector("#online-count");
const userList = document.querySelector("#user-list");
const messageList = document.querySelector("#message-list");
const messageTemplate = document.querySelector("#message-template");
const loadHistoryButton = document.querySelector("#load-history");
const textMessage = document.querySelector("#text-message");
const sendTextButton = document.querySelector("#send-text");
const fileInput = document.querySelector("#file-input");
const recordToggle = document.querySelector("#record-toggle");
const recordState = document.querySelector("#record-state");

function setConnectionStatus(text) {
    connectionState.textContent = text;
}

function setUsers(users) {
    userList.innerHTML = "";
    onlineCount.textContent = String(users.length);
    if (!users.length) {
        const item = document.createElement("li");
        item.textContent = "当前没有在线用户";
        userList.appendChild(item);
        return;
    }

    users.forEach((username) => {
        const item = document.createElement("li");
        item.textContent = username;
        userList.appendChild(item);
    });
}

function ensureMessageArea() {
    if (!messageList.children.length) {
        const empty = document.createElement("div");
        empty.className = "empty-state";
        empty.textContent = "聊天室消息会显示在这里，文本消息会自动同步到 monitor_system 做检测。";
        messageList.appendChild(empty);
    }
}

function clearEmptyState() {
    const empty = messageList.querySelector(".empty-state");
    if (empty) {
        empty.remove();
    }
}

function formatTime(isoTime) {
    return new Date(isoTime).toLocaleString("zh-CN", { hour12: false });
}

function moderationLabel(action) {
    if (action === "block") return "拦截";
    if (action === "review") return "警示";
    return "通过";
}

function appendSystemNotice(content) {
    appendMessage({
        type: "system",
        username: "system",
        content,
        created_at: new Date().toISOString(),
        message_id: null,
    });
}

function findMessageNode(messageId) {
    if (messageId == null) {
        return null;
    }
    return messageList.querySelector(`[data-message-id="${String(messageId)}"]`);
}

function applyModeration(event) {
    console.log("applyModeration 被调用:", event);
    const action = String(event.moderation_action || "").toLowerCase();
    const label = moderationLabel(action);
    const node = findMessageNode(event.message_id);

    if (action === "block") {
        if (node) {
            node.remove();
            if (!messageList.children.length) {
                ensureMessageArea();
            }
        }

        appendSystemNotice(
            `一条消息已被${label}${
                event.moderation_category ? `（${event.moderation_category}）` : ""
            }。`
        );
        return;
    }
}
// 111
// function appendMessage(event) {
//     if (event.type === "moderation") {
//         applyModeration(event);
//         return;
//     }

//     clearEmptyState();
//     const node = messageTemplate.content.firstElementChild.cloneNode(true);

//     //  下方新加三行
//     if (event.message_id != null) {
//         node.dataset.messageId = String(event.message_id);
//     }

//     node.classList.toggle("system", event.type === "system" || event.type === "error");

//     if (event.message_id != null) {
//         node.dataset.messageId = String(event.message_id);
//     }

//     node.querySelector(".message-user").textContent = event.username || "system";
//     node.querySelector(".message-type").textContent = String(event.type || "system").toUpperCase();
//     node.querySelector(".message-time").textContent = formatTime(
//         event.created_at || new Date().toISOString()
//     );

//     const body = node.querySelector(".message-body");

//     if (event.type === "text" || event.type === "system" || event.type === "error") {
//         body.innerHTML = event.content || "";  // innerHTML本来是textContent 111
//     } else if (event.type === "image") {
//         const label = document.createElement("p");
//         label.textContent = `${event.file_name} (${event.mime_type})`;
//         const image = document.createElement("img");
//         image.src = event.media_url;
//         image.alt = event.file_name;
//         body.append(label, image);
//     } else if (event.type === "voice") {
//         const label = document.createElement("p");
//         label.textContent = `${event.file_name} (${event.mime_type})`;
//         const audio = document.createElement("audio");
//         audio.src = event.media_url;
//         audio.controls = true;
//         body.append(label, audio);
//     }

//     messageList.appendChild(node);
//     messageList.scrollTop = messageList.scrollHeight;
// }

function appendMessage(event) {
    if (event.type === "moderation") {
        applyModeration(event);
        return;
    }

    clearEmptyState();
    const node = messageTemplate.content.firstElementChild.cloneNode(true);

    if (event.message_id != null) {
        node.dataset.messageId = String(event.message_id);
    }

    node.classList.toggle("system", event.type === "system" || event.type === "error");

    node.querySelector(".message-user").textContent = event.username || "system";
    node.querySelector(".message-type").textContent = String(event.type || "system").toUpperCase();
    node.querySelector(".message-time").textContent = formatTime(
        event.created_at || new Date().toISOString()
    );

    const body = node.querySelector(".message-body");

    if (event.type === "text" || event.type === "system" || event.type === "error") {
        body.innerHTML = event.content || "";
    } else if (event.type === "image") {
        const label = document.createElement("p");
        // 检查文件名是否包含警告
        if (event.file_name && event.file_name.startsWith("⚠️警告")) {
            const warningSpan = document.createElement("span");
            warningSpan.style.backgroundColor = "#ffc53d";
            warningSpan.style.color = "#000000";
            warningSpan.style.fontWeight = "bold";
            warningSpan.style.padding = "2px 8px";
            warningSpan.style.borderRadius = "12px";
            warningSpan.style.fontSize = "12px";
            warningSpan.style.marginRight = "8px";
            warningSpan.textContent = "⚠️ 警告";
            label.appendChild(warningSpan);
            const fileNameSpan = document.createElement("span");
            fileNameSpan.textContent = event.file_name.replace("⚠️警告 ", "");
            label.appendChild(fileNameSpan);
        } else {
            label.textContent = `${event.file_name} (${event.mime_type})`;
        }
        const image = document.createElement("img");
        image.src = event.media_url;
        image.alt = event.file_name;
        body.append(label, image);
    } else if (event.type === "voice") {
        const label = document.createElement("p");
        // 同样处理语音文件
        if (event.file_name && event.file_name.startsWith("⚠️警告")) {
            const warningSpan = document.createElement("span");
            warningSpan.style.backgroundColor = "#ffc53d";
            warningSpan.style.color = "#000000";
            warningSpan.style.padding = "2px 8px";
            warningSpan.style.borderRadius = "12px";
            warningSpan.style.fontSize = "12px";
            warningSpan.style.marginRight = "8px";
            warningSpan.textContent = "⚠️ 警告";
            label.appendChild(warningSpan);
            const fileNameSpan = document.createElement("span");
            fileNameSpan.textContent = event.file_name.replace("⚠️警告 ", "");
            label.appendChild(fileNameSpan);
        } else {
            label.textContent = `${event.file_name} (${event.mime_type})`;
        }
        const audio = document.createElement("audio");
        audio.src = event.media_url;
        audio.controls = true;
        body.append(label, audio);
    }

    messageList.appendChild(node);
    messageList.scrollTop = messageList.scrollHeight;
}


async function loadSnapshot() {
    if (!state.room) {
        return;
    }

    const response = await fetch(`/api/rooms/${encodeURIComponent(state.room)}/snapshot`);
    const snapshot = await response.json();
    roomTitle.textContent = snapshot.room;
    messageList.innerHTML = "";

    if (!snapshot.messages.length) {
        ensureMessageArea();
    } else {
        snapshot.messages.forEach(appendMessage);
    }

    setUsers(snapshot.users.map((item) => item.username));
}

function connectSocket() {
    if (state.socket) {
        state.socket.close();
    }

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const url = `${protocol}//${window.location.host}/ws/chat?room=${encodeURIComponent(state.room)}&username=${encodeURIComponent(state.username)}`;
    const socket = new WebSocket(url);
    state.socket = socket;
    setConnectionStatus("连接中...");

    socket.addEventListener("open", () => {
        setConnectionStatus("已连接");
    });

    socket.addEventListener("close", () => {
        setConnectionStatus("已断开");
    });

    socket.addEventListener("error", () => {
        setConnectionStatus("连接异常");
    });

    socket.addEventListener("message", (raw) => {
        const event = JSON.parse(raw.data);
        console.log("WebSocket 收到消息:", event);  // 添加这行

        if (event.type === "presence") {
            setUsers(event.users || []);
            return;
        }

        if (event.type === "moderation") {
            console.log("收到 moderation 事件");  // 添加这行
            applyModeration(event);
            return;
        }

        if (event.type === "error") {
            appendMessage(event);
            return;
        }

        appendMessage(event);
    });
}

function sendJson(payload) {
    console.log("sendJson 被调用，payload:", payload, new Error().stack); // 添加调用栈
    if (!state.socket || state.socket.readyState !== WebSocket.OPEN) {
        appendMessage({
            type: "system",
            username: "system",
            content: "WebSocket 还没有连接成功，请先加入聊天室。",
            created_at: new Date().toISOString(),
        });
        return;
    }

    state.socket.send(JSON.stringify(payload));
}

async function fileToBase64(file) {
    const dataUrl = await new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(reader.error);
        reader.readAsDataURL(file);
    });
    return dataUrl.split(",")[1];
}

async function sendImage(file) {
    const contentBase64 = await fileToBase64(file);
    sendJson({
        type: "image",
        file_name: file.name,
        mime_type: file.type || "application/octet-stream",
        content_base64: contentBase64,
    });
}

async function sendAudio(file) {
    const contentBase64 = await fileToBase64(file);
    sendJson({
        type: "voice",
        file_name: file.name,
        mime_type: file.type || "audio/webm",
        content_base64: contentBase64,
    });
}

// async function toggleRecording() {
//     if (!navigator.mediaDevices?.getUserMedia) {
//         recordState.textContent = "当前浏览器不支持录音。";
//         return;
//     }

//     if (state.mediaRecorder && state.mediaRecorder.state === "recording") {
//         state.mediaRecorder.stop();
//         return;
//     }

//     const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
//     state.chunks = [];
//     state.mediaRecorder = new MediaRecorder(stream);

//     state.mediaRecorder.addEventListener("dataavailable", (event) => {
//         if (event.data.size > 0) {
//             state.chunks.push(event.data);
//         }
//     });

//     state.mediaRecorder.addEventListener("stop", async () => {
//         const blob = new Blob(state.chunks, {
//             type: state.mediaRecorder.mimeType || "audio/webm",
//         });

//         const file = new File([blob], `voice-${Date.now()}.webm`, {
//             type: blob.type || "audio/webm",
//         });

//         const contentBase64 = await fileToBase64(file);
//         sendJson({
//             type: "voice",
//             file_name: file.name,
//             mime_type: file.type || "audio/webm",
//             content_base64: contentBase64,
//         });

//         stream.getTracks().forEach((track) => track.stop());
//         recordToggle.classList.remove("is-recording");
//         recordToggle.textContent = "开始录音";
//         recordState.textContent = "录音已发送";
//     });

//     state.mediaRecorder.start();
//     recordToggle.classList.add("is-recording");
//     recordToggle.textContent = "停止录音";
//     recordState.textContent = "录音中...";
// }

async function toggleRecording() {
    if (!navigator.mediaDevices?.getUserMedia) {
        recordState.textContent = "当前浏览器不支持录音。";
        return;
    }

    if (state.mediaRecorder && state.mediaRecorder.state === "recording") {
        state.mediaRecorder.stop();
        return;
    }

    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.chunks = [];
    state.mediaRecorder = new MediaRecorder(stream);

    state.mediaRecorder.addEventListener("dataavailable", (event) => {
        if (event.data.size > 0) {
            state.chunks.push(event.data);
        }
    });

    let isProcessing = false; // 防抖标志
    state.mediaRecorder.addEventListener("stop", async () => {
        if (isProcessing) return;
        isProcessing = true;
        try {
            const blob = new Blob(state.chunks, {
                type: state.mediaRecorder.mimeType || "audio/webm",
            });

            const file = new File([blob], `voice-${Date.now()}.webm`, {
                type: blob.type || "audio/webm",
            });

            const contentBase64 = await fileToBase64(file);
            sendJson({
                type: "voice",
                file_name: file.name,
                mime_type: file.type || "audio/webm",
                content_base64: contentBase64,
            });

            stream.getTracks().forEach((track) => track.stop());
            recordToggle.classList.remove("is-recording");
            recordToggle.textContent = "开始录音";
            recordState.textContent = "录音已发送";
        } finally {
            isProcessing = false;
        }
    });

    state.mediaRecorder.start();
    recordToggle.classList.add("is-recording");
    recordToggle.textContent = "停止录音";
    recordState.textContent = "录音中...";
}

joinForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    state.username = usernameInput.value.trim();
    state.room = roomInput.value.trim() || "monitor-room";

    if (!state.username) {
        usernameInput.focus();
        return;
    }

    await loadSnapshot();
    connectSocket();
});

loadHistoryButton.addEventListener("click", () => {
    loadSnapshot();
});

sendTextButton.addEventListener("click", () => {
    const content = textMessage.value.trim();
    if (!content) {
        return;
    }

    sendJson({ type: "text", content });
    textMessage.value = "";
});

textMessage.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
        event.preventDefault();
        sendTextButton.click();
    }
});
console.log("绑定前检查 fileInput:", fileInput);
fileInput.addEventListener("change", async (event) => {
    console.log("文件选择变化, files:", event.target.files);  // 添加这行
    const [file] = event.target.files;
    if (!file) {
        return;
    }
    console.log("文件类型:", file.type);  // 添加这行

    // 根据文件类型判断发送方式
    if (file.type.startsWith("image/")) {
        await sendImage(file);
    } else if (file.type.startsWith("audio/") || file.name.endsWith(".webm") || file.name.endsWith(".wav")) {
        await sendAudio(file);
    } else {
        appendSystemNotice(`不支持的文件类型: ${file.type || file.name}`);
    }
    
    fileInput.value = "";
});

recordToggle.addEventListener("click", () => {
    toggleRecording().catch((error) => {
        recordState.textContent = `录音失败: ${error.message}`;
    });
});

ensureMessageArea();
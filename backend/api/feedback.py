from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(
    prefix="/feedback",
    tags=["Feedback"],
)


@router.get("", response_class=HTMLResponse)
def feedback_page():
    """Automatically submit feedback from an email link."""

    return HTMLResponse(
        content="""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport"
          content="width=device-width, initial-scale=1.0">

    <meta name="referrer" content="no-referrer">

    <title>Cogniflow AI - Feedback</title>

    <style>
        body {
            font-family: Arial, sans-serif;
            background: #f4f6f9;
            display: flex;
            justify-content: center;
            align-items: center;
            min-height: 100vh;
            margin: 0;
        }

        .container {
            text-align: center;
            padding: 32px;
        }

        h2 {
            color: #1e293b;
        }

        p {
            color: #64748b;
        }
    </style>
</head>

<body>

    <div class="container">
        <h2>Cogniflow AI</h2>

        <p id="message">
            Submitting your feedback...
        </p>

        <noscript>
            Please enable JavaScript to submit your feedback.
        </noscript>
    </div>

    <form
        id="feedback-form"
        method="POST"
        action="http://localhost:5678/webhook/ticket-feedback"
        hidden
    >
        <input type="hidden" name="ticket_id">
        <input type="hidden" name="feedback_token">
        <input type="hidden" name="solved">
    </form>

    <script>
        const params = new URLSearchParams(
            window.location.hash.slice(1)
        );

        const ticketId = params.get("ticket_id");
        const token = params.get("feedback_token");
        const solved = params.get("solved");

        const form = document.getElementById("feedback-form");
        const message = document.getElementById("message");

        history.replaceState(null, "", window.location.pathname);

        if (
            !ticketId ||
            !token ||
            !["true", "false"].includes(solved)
        ) {
            message.textContent = "Invalid feedback link.";
        } else {
            form.elements["ticket_id"].value = ticketId;
            form.elements["feedback_token"].value = token;
            form.elements["solved"].value = solved;

            form.submit();
        }
    </script>

</body>
</html>
""",
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
        },
    )
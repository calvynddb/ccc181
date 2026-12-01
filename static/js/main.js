const joinForm = document.getElementById("join-form");
if (joinForm) {
  const joinButton = joinForm.querySelector("button[type=submit]");
  const joinLabel = joinButton ? joinButton.textContent : "";
  // Coming back with the browser's Back button restores the page as it was left.
  window.addEventListener("pageshow", () => {
    if (joinButton) {
      joinButton.disabled = false;
      joinButton.textContent = joinLabel;
    }
  });
  joinForm.addEventListener("submit", () => {
    const button = joinForm.querySelector("button[type=submit]");
    if (button) {
      button.disabled = true;
      button.textContent = "Getting your ticket…";
    }
  });
}

const confirmDialog = document.getElementById("confirm-dialog");
if (confirmDialog) {
  const confirmation = new bootstrap.Modal(confirmDialog);
  const confirmButton = document.getElementById("confirm-submit");
  let pendingForm = null;
  let pendingSubmitter = null;
  let approvedForm = null;

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (approvedForm === form) {
        approvedForm = null;
        return;
      }
      event.preventDefault();
      pendingForm = form;
      pendingSubmitter = event.submitter;
      document.getElementById("confirm-message").textContent = form.dataset.confirm;
      confirmButton.disabled = false;
      confirmation.show();
    });
  });
  confirmDialog.addEventListener("shown.bs.modal", () => {
    confirmDialog.querySelector("[data-bs-dismiss='modal']").focus();
  });
  confirmDialog.addEventListener("hidden.bs.modal", () => {
    pendingSubmitter?.focus();
    pendingForm = null;
    pendingSubmitter = null;
  });
  confirmButton.addEventListener("click", () => {
    if (!pendingForm) return;
    confirmButton.disabled = true;
    approvedForm = pendingForm;
    pendingForm.requestSubmit(pendingSubmitter);
    confirmation.hide();
  });
}

const liveStatus = document.getElementById("live-status");
if (liveStatus) {
  const statusUrl = liveStatus.dataset.statusUrl;
  const statusBadge = document.getElementById("ticket-status");
  const position = document.getElementById("ticket-position");
  const leaveAction = document.getElementById("leave-action");
  const holdAction = document.getElementById("hold-action");
  const resumeAction = document.getElementById("resume-action");
  const holdNote = document.getElementById("hold-note");
  const queueNote = document.getElementById("queue-note");
  const badgeClasses = {
    waiting: "text-bg-warning",
    "on-hold": "text-bg-info",
    called: "text-bg-success",
    served: "text-bg-secondary",
    "no-show": "text-bg-danger",
    left: "text-bg-secondary",
  };

  async function refreshStatus() {
    try {
      const response = await fetch(statusUrl, { headers: { Accept: "application/json" } });
      if (!response.ok) return;
      const data = await response.json();

      statusBadge.textContent = data.status;
      Object.values(badgeClasses).forEach((className) => statusBadge.classList.remove(className));
      statusBadge.classList.add(badgeClasses[data.status] || "text-bg-secondary");

      if (data.status === "waiting") {
        position.textContent = `You are number ${data.position} of ${data.in_line} in line.${data.position === 1 ? " You're next!" : ""}`;
      } else if (data.status === "called") {
        position.textContent = `Please go to ${data.station_id || "your assigned PC"} by ${data.claim_until} so staff can start your session. After this time, the PC will be offered to someone else.`;
      } else if (data.status === "on-hold") {
        position.textContent = `Your place is on hold until ${data.held_until}.`;
      } else if (data.status === "served") {
        position.textContent = `Your session has started${data.station_id ? ` at ${data.station_id}` : ""}`;
      } else if (data.status === "left") {
        position.textContent = "You left the queue. You can join again whenever you're ready.";
      } else {
        if (data.hold_expired) {
          position.textContent = "Your hold has expired, but you can join the queue again whenever you're ready.";
        } else if (data.was_called) {
          position.textContent = "Your ticket was marked as a no-show and the PC is available to other customers.";
        } else {
          position.textContent = "This ticket is no longer in the queue.";
        }
      }

      if (leaveAction) {
        leaveAction.hidden = !["waiting", "called", "on-hold"].includes(data.status);
      }
      if (holdAction) holdAction.hidden = data.status !== "waiting";
      if (resumeAction) resumeAction.hidden = data.status !== "on-hold";
      if (holdNote) holdNote.hidden = data.status !== "on-hold";
      if (queueNote) queueNote.hidden = data.status === "on-hold";
    } catch (error) {
      console.warn("Could not refresh ticket status", error);
    }
  }

  refreshStatus();
  window.setInterval(refreshStatus, 10000);
}

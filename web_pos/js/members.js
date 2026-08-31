// Lazy load member management to improve initial page load
WebPOS.prototype.initializeMemberManagement = function () {
  document.getElementById("add-member-btn").addEventListener("click", () => {
    this.showMemberModal();
  });

  document.getElementById("member-search").addEventListener("input", (e) => {
    this.filterMembers(e.target.value);
  });

  document
    .getElementById("close-member-modal")
    .addEventListener("click", () => {
      this.hideMemberModal();
    });

  document.getElementById("cancel-member").addEventListener("click", () => {
    this.hideMemberModal();
  });

  document.getElementById("member-form").addEventListener("submit", (e) => {
    e.preventDefault();
    this.saveMember();
  });

  document
    .getElementById("close-payment-modal")
    .addEventListener("click", () => {
      this.hidePaymentModal();
    });

  document.getElementById("cancel-payment").addEventListener("click", () => {
    this.hidePaymentModal();
  });

  document.getElementById("payment-form").addEventListener("submit", (e) => {
    e.preventDefault();
    this.processPayment();
  });

  // Show/hide road name field based on membership type
  document
    .getElementById("member-membership-type")
    .addEventListener("change", (e) => {
      const roadNameField = document.getElementById("member-road-name");
      const roadNameLabel = roadNameField.previousElementSibling;
      if (e.target.value === "Patch") {
        roadNameField.style.display = "block";
        roadNameLabel.style.display = "block";
        roadNameField.placeholder = "Enter road name for Patch member";
      } else {
        roadNameField.style.display = "block";
        roadNameLabel.style.display = "block";
        roadNameField.placeholder = "Leave empty for non-Patch members";
        roadNameField.value = "";
      }
    });
  document
    .getElementById("close-member-details-modal")
    .addEventListener("click", () => {
      this.hideMemberDetailsModal();
    });
};

WebPOS.prototype.loadMembers = async function () {
  try {
    this.members = await this.apiRequest("/members?active_only=true");

    // Populate the member select dropdown
    const memberSelect = document.getElementById("member-select");
    const memberGroup = memberSelect.querySelector("optgroup");

    // Clear existing member options
    memberGroup.innerHTML = "";

    // Add member options
    this.members.forEach((member) => {
      const option = document.createElement("option");
      option.value = member.id;

      // Use road name for Patch members, otherwise use first/last name
      let displayName;
      if (
        member.membership_type === "Patch" &&
        member.road_name &&
        member.road_name.trim()
      ) {
        displayName = `${member.road_name} (${member.membership_type})`;
      } else {
        displayName = `${member.first_name} ${member.last_name} (${member.membership_type})`;
      }

      option.textContent = displayName;
      memberGroup.appendChild(option);
    });

    // Populate the Sales Reports customer filter
    this.populateTransactionMemberFilter();

    console.log(`Loaded ${this.members.length} members`);
  } catch (error) {
    console.error("Failed to load members:", error);
    this.showAlert(
      "pos-alerts",
      `Failed to load members: ${error.message}`,
      "error",
    );
  }
};

WebPOS.prototype.populateTransactionMemberFilter = function () {
  const select = document.getElementById("transaction-member-filter");

  if (!select) {
    return;
  }

  select.innerHTML = '<option value="">All Customers</option>';

  this.members.forEach((member) => {
    const option = document.createElement("option");

    option.value = member.id;

    option.textContent = `${member.first_name} ${member.last_name}`;

    select.appendChild(option);
  });
};

WebPOS.prototype.selectMember = async function (memberId) {
  const memberBalanceDiv = document.getElementById("member-balance");

  if (!memberId) {
    this.selectedMember = null;
    memberBalanceDiv.style.display = "none";
    this.renderCart();
    return;
  }

  try {
    const memberAccount = await this.apiRequest(`/members/${memberId}/account`);
    this.selectedMember = memberAccount;

    // Show member balance info
    document.getElementById("balance-amount").textContent =
      `$${Math.abs(memberAccount.current_balance).toFixed(2)}`;
    const statusSpan = document.getElementById("balance-status");

    if (memberAccount.current_balance > 0) {
      statusSpan.textContent = `(Owes $${memberAccount.current_balance.toFixed(2)})`;
      statusSpan.className = "balance-status balance-owed";
    } else if (memberAccount.current_balance < 0) {
      statusSpan.textContent = `(Credit $${Math.abs(memberAccount.current_balance).toFixed(2)})`;
      statusSpan.className = "balance-status balance-credit";
    } else {
      statusSpan.textContent = `(Even)`;
      statusSpan.className = "balance-status balance-even";
    }

    memberBalanceDiv.style.display = "block";
    this.renderCart();
  } catch (error) {
    console.error("Failed to get member account:", error);
    this.showAlert(
      "pos-alerts",
      `Failed to load member account: ${error.message}`,
      "error",
    );
    this.selectedMember = null;
    memberBalanceDiv.style.display = "none";
    this.renderCart();
  }
};

// Member Management Methods (lazy loaded)
WebPOS.prototype.loadMembersForManagement = async function () {
  try {
    const memberList = document.getElementById("member-list");
    memberList.innerHTML =
      '<div id="member-loading" class="loading">Loading members...</div>';

    const memberAccounts = await this.apiRequest("/members/accounts");
    this.allMemberAccounts = memberAccounts;
    this.filteredMembers = memberAccounts;

    this.renderMemberList();
  } catch (error) {
    console.error("Failed to load member accounts:", error);
    const memberList = document.getElementById("member-list");
    memberList.innerHTML = '<div class="loading">Failed to load members</div>';
    this.showAlert(
      "member-alerts",
      `Failed to load members: ${error.message}`,
      "error",
    );
  }
};

WebPOS.prototype.renderMemberList = function () {
  const memberList = document.getElementById("member-list");

  if (this.filteredMembers.length === 0) {
    memberList.innerHTML = '<div class="loading">No members found</div>';
    return;
  }

  const fragment = document.createDocumentFragment();

  this.filteredMembers.forEach((member) => {
    const balanceClass =
      member.current_balance > 0
        ? "balance-owed"
        : member.current_balance < 0
          ? "balance-credit"
          : "balance-even";

    const balanceText =
      member.current_balance > 0
        ? `Owes $${member.current_balance.toFixed(2)}`
        : member.current_balance < 0
          ? `Credit $${Math.abs(member.current_balance).toFixed(2)}`
          : "Even";

    const memberCard = document.createElement("div");
    memberCard.className = "member-card";
    memberCard.innerHTML = `
    <div class="member-info">
        <div class="member-name">
            ${this.escapeHtml(member.member_name)}
        </div>

        <div class="member-details">
            ID: ${member.member_id} | Status: ${member.account_status}
        </div>

        <div class="member-account-summary">
            <div class="member-account-stat">
                <span class="member-stat-label">
                    Account Balance
                </span>
                <span class="member-stat-value ${balanceClass}">
                    ${balanceText}
                </span>
            </div>

            <div class="member-account-stat">
                <span class="member-stat-label">
                    Credit Limit
                </span>
                <span class="member-stat-value">
                    $${member.credit_limit.toFixed(2)}
                </span>
            </div>
        </div>
    </div>

    <div class="member-actions">
        <button
            class="btn btn-primary"
            onclick="pos.editMember(${member.member_id})"
        >
            ✏️ Edit
        </button>

        <button
            class="btn btn-success"
            onclick="pos.showPaymentModal(
                ${member.member_id},
                '${this.escapeHtml(member.member_name).replace(/'/g, "\\'")}'
            )"
        >
            💰 Payment
        </button>

        <button
            class="btn btn-info"
            onclick="pos.viewMemberDetails(${member.member_id})"
        >
            👁️ Details
        </button>

        <button
            class="btn btn-danger"
            onclick="pos.deleteMember(
                ${member.member_id},
                '${this.escapeHtml(member.member_name).replace(/'/g, "\\'")}'
            )"
        >
            🗑️ Delete
        </button>
    </div>
`;
    fragment.appendChild(memberCard);
  });

  memberList.innerHTML = "";
  memberList.appendChild(fragment);
};

WebPOS.prototype.filterMembers = function (searchTerm) {
  const term = searchTerm.toLowerCase();
  if (!term) {
    this.filteredMembers = this.allMemberAccounts || [];
    this.renderMemberList();
    return;
  }

  this.filteredMembers = (this.allMemberAccounts || []).filter(
    (member) =>
      member.member_name.toLowerCase().includes(term) ||
      member.member_id.toString().includes(term),
  );

  this.renderMemberList();
};

WebPOS.prototype.showMemberModal = function (memberId = null) {
  this.editingMember = memberId;
  const modal = document.getElementById("member-modal");
  const title = document.getElementById("member-modal-title");
  const form = document.getElementById("member-form");

  if (memberId) {
    title.textContent = "Edit Member";
    this.loadMemberForEdit(memberId);
  } else {
    title.textContent = "Add New Member";
    form.reset();
    document.getElementById("member-credit-limit").value = "100";
  }

  modal.style.display = "flex";
};

WebPOS.prototype.loadMemberForEdit = async function (memberId) {
  try {
    const members = await this.apiRequest("/members");
    const member = members.find((m) => m.id === memberId);

    if (member) {
      document.getElementById("member-first-name").value =
        member.first_name || "";
      document.getElementById("member-last-name").value =
        member.last_name || "";
      document.getElementById("member-road-name").value =
        member.road_name || "";
      document.getElementById("member-email").value = member.email || "";
      document.getElementById("member-phone").value = member.phone || "";
      document.getElementById("member-membership-type").value =
        member.membership_type || "";

      // Load account details for credit limit
      try {
        const account = await this.apiRequest(`/members/${memberId}/account`);
        document.getElementById("member-credit-limit").value =
          account.credit_limit || 100;
      } catch (accountError) {
        console.warn("Could not load account details:", accountError);
      }
    }
  } catch (error) {
    console.error("Failed to load member for editing:", error);
    this.showAlert(
      "member-alerts",
      `Failed to load member details: ${error.message}`,
      "error",
    );
  }
};

WebPOS.prototype.hideMemberModal = function () {
  document.getElementById("member-modal").style.display = "none";
  this.editingMember = null;
};

WebPOS.prototype.saveMember = async function () {
  const formData = {
    first_name: document.getElementById("member-first-name").value.trim(),
    last_name: document.getElementById("member-last-name").value.trim(),
    road_name: document.getElementById("member-road-name").value.trim() || null,
    email: document.getElementById("member-email").value.trim() || null,
    phone: document.getElementById("member-phone").value.trim() || null,
    membership_type: document.getElementById("member-membership-type").value,
    initial_credit_limit:
      parseFloat(document.getElementById("member-credit-limit").value) || 100,
  };

  if (
    !formData.first_name ||
    !formData.last_name ||
    !formData.membership_type
  ) {
    this.showAlert(
      "member-alerts",
      "Please fill in all required fields",
      "error",
    );
    return;
  }

  try {
    const saveBtn = document.getElementById("save-member");
    saveBtn.disabled = true;
    saveBtn.textContent = "Saving...";

    if (this.editingMember) {
      await this.apiRequest(`/members/${this.editingMember}`, "PUT", formData);
    } else {
      await this.apiRequest("/members", "POST", formData);
    }

    this.showAlert(
      "member-alerts",
      `Member ${this.editingMember ? "updated" : "created"} successfully!`,
      "success",
    );

    this.hideMemberModal();
    this.loadMembersForManagement();
    this.loadMembers(); // refresh dropdown
  } catch (error) {
    console.error("Failed to save member:", error);
    this.showAlert(
      "member-alerts",
      `Failed to save member: ${error.message}`,
      "error",
    );
  } finally {
    const saveBtn = document.getElementById("save-member");
    saveBtn.disabled = false;
    saveBtn.textContent = "Save Member";
  }
};

WebPOS.prototype.editMember = function (memberId) {
  this.showMemberModal(memberId);
};

WebPOS.prototype.showPaymentModal = function (memberId, memberName) {
  this.editingMember = memberId;
  const modal = document.getElementById("payment-modal");
  const memberInfo = document.getElementById("payment-member-info");

  memberInfo.innerHTML = `
            <div class="member-card">
                <div class="member-name">${this.escapeHtml(memberName)}</div>
                <div class="member-details">Recording payment for Member ID: ${memberId}</div>
            </div>
        `;

  document.getElementById("payment-form").reset();
  modal.style.display = "flex";
};

WebPOS.prototype.hidePaymentModal = function () {
  document.getElementById("payment-modal").style.display = "none";
  this.editingMember = null;
};

WebPOS.prototype.processPayment = async function () {
  const paymentAmount = parseFloat(
    document.getElementById("payment-amount").value,
  );
  const paymentNote = document.getElementById("payment-note").value.trim();

  if (!paymentAmount || paymentAmount <= 0) {
    this.showAlert(
      "member-alerts",
      "Please enter a valid payment amount",
      "error",
    );
    return;
  }

  try {
    const saveBtn = document.getElementById("save-payment");
    saveBtn.disabled = true;
    saveBtn.textContent = "Processing...";

    const result = await this.apiRequest(
      `/members/${this.editingMember}/payment`,
      "POST",
      {
        member_id: this.editingMember,
        payment_amount: paymentAmount,
        note: paymentNote || `Payment - $${paymentAmount.toFixed(2)}`,
      },
    );

    this.showAlert(
      "member-alerts",
      `Payment processed! ${result.member_name}: $${result.payment_amount} - New balance: ${result.new_balance > 0 ? "Owes $" + result.new_balance.toFixed(2) : result.new_balance < 0 ? "Credit $" + Math.abs(result.new_balance).toFixed(2) : "Even"}`,
      "success",
    );

    this.hidePaymentModal();
    this.loadMembersForManagement();
  } catch (error) {
    console.error("Failed to process payment:", error);
    this.showAlert(
      "member-alerts",
      `Payment failed: ${error.message}`,
      "error",
    );
  } finally {
    const saveBtn = document.getElementById("save-payment");
    saveBtn.disabled = false;
    saveBtn.textContent = "Process Payment";
  }
};

WebPOS.prototype.deleteMember = async function (memberId, memberName) {
  if (
    !confirm(
      `Are you sure you want to delete member "${memberName}"?\n\nNote: If they have transaction history, they'll be deactivated instead of permanently deleted.`,
    )
  ) {
    return;
  }

  try {
    const result = await this.apiRequest(`/members/${memberId}`, "DELETE");

    this.showAlert("member-alerts", `✅ ${result.message}`, "success");
    this.loadMembersForManagement();
  } catch (error) {
    console.error("Failed to delete member:", error);
    this.showAlert("member-alerts", `Delete failed: ${error.message}`, "error");
  }
};

WebPOS.prototype.viewMemberDetails = async function (memberId) {
  const modal = document.getElementById("member-details-modal");
  const summary = document.getElementById("member-details-summary");
  const activityBody = document.getElementById("member-details-activity");

  modal.style.display = "flex";

  summary.innerHTML = `
    <div class="loading">Loading member details...</div>
  `;

  activityBody.innerHTML = `
    <tr>
      <td colspan="4">Loading activity...</td>
    </tr>
  `;

  try {
    const members = await this.apiRequest("/members");

    const member = members.find((m) => m.id === memberId);

    if (!member) {
      throw new Error("Member not found");
    }

    const account = await this.apiRequest(`/members/${memberId}/account`);

    const activity = await this.apiRequest(
      `/activity?member_id=${memberId}&limit=100`,
    );

    const currentBalance = account.current_balance ?? 0;
    const creditLimit = account.credit_limit ?? 0;

    const availableCredit = Math.max(
      0,
      creditLimit - Math.max(0, currentBalance),
    );

    summary.innerHTML = `
      <div class="member-details-grid">
        <div>
          <strong>Name</strong>
          <span>
            ${this.escapeHtml(`${member.first_name} ${member.last_name}`)}
          </span>
        </div>

        <div>
          <strong>Road Name</strong>
          <span>
            ${this.escapeHtml(member.road_name || "—")}
          </span>
        </div>

        <div>
          <strong>Member ID</strong>
          <span>${member.id}</span>
        </div>

        <div>
          <strong>Membership Type</strong>
          <span>
            ${this.escapeHtml(member.membership_type || "—")}
          </span>
        </div>

        <div>
          <strong>Email</strong>
          <span>
            ${this.escapeHtml(member.email || "—")}
          </span>
        </div>

        <div>
          <strong>Phone</strong>
          <span>
            ${this.escapeHtml(member.phone || "—")}
          </span>
        </div>

        <div>
          <strong>Current Balance</strong>
          <span>$${currentBalance.toFixed(2)}</span>
        </div>

        <div>
          <strong>Credit Limit</strong>
          <span>$${creditLimit.toFixed(2)}</span>
        </div>

        <div>
          <strong>Available Credit</strong>
          <span>$${availableCredit.toFixed(2)}</span>
        </div>
      </div>
    `;

    if (!activity.length) {
      activityBody.innerHTML = `
        <tr>
          <td colspan="4">No account activity found.</td>
        </tr>
      `;
    } else {
      activityBody.innerHTML = activity
        .map((entry) => {
          const date = new Date(entry.timestamp);

          return `
            <tr>
              <td>${date.toLocaleString()}</td>

              <td>
                ${this.escapeHtml(entry.activity_type)}
              </td>

              <td>
                ${this.escapeHtml(entry.payment_method || "—")}
              </td>

              <td>
                ${
                  entry.amount < 0
                    ? `-$${Math.abs(entry.amount).toFixed(2)}`
                    : `$${entry.amount.toFixed(2)}`
                }
              </td>
            </tr>
          `;
        })
        .join("");
    }

    document.getElementById("member-details-edit-btn").onclick = () => {
      modal.style.display = "none";
      this.editMember(memberId);
    };

    document.getElementById("member-details-payment-btn").onclick = () => {
      modal.style.display = "none";

      this.showPaymentModal(
        memberId,
        `${member.first_name} ${member.last_name}`,
      );
    };
  } catch (error) {
    console.error("Failed to load member details:", error);

    summary.innerHTML = `
      <div class="loading">
        Failed to load member details.
      </div>
    `;

    activityBody.innerHTML = "";
  }
};

WebPOS.prototype.hideMemberDetailsModal = function () {
  document.getElementById("member-details-modal").style.display = "none";
};

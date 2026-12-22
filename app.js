// ============================================================
// ParkSmart - Website ka logic (JavaScript)
//
// Ye file backend (Flask) se baat karti hai:
//   - slots ki halat mangti hai (har 5 second me)
//   - booking bhejti hai
//   - booking history dikhati hai
// ============================================================


// Backend ka address.
//  - Laptop par START_HERE.bat se chalate time:  "" (khali) hi rehne do
//  - PythonAnywhere par deploy karne ke baad, GitHub Pages wali website me yahan
//    apna address likho, jaise:  "https://yourname.pythonanywhere.com"
var API_BASE = "";

var RATE_PER_HOUR = 30;

// Jo slot user ne choose kiya hai
var selectedSlot = null;

// Booking history (CSV download ke liye yaad rakhte hain)
var historyRows = [];


// ------------------------------------------------------------
// Chhote helper functions
// ------------------------------------------------------------

// document.getElementById ka short naam
function get(id) {
  return document.getElementById(id);
}

// Text ko safe banata hai (taaki koi HTML na ghusa sake)
function safeText(text) {
  var div = document.createElement("div");
  div.textContent = String(text);
  return div.innerHTML;
}

// "2026-12-21T14:30:00" ko "21/12/2026 14:30" banata hai
function prettyTime(isoText) {
  var parts = isoText.split("T");
  var dateParts = parts[0].split("-");
  var day = dateParts[2];
  var month = dateParts[1];
  var year = dateParts[0];
  var time = parts[1].substring(0, 5);
  return day + "/" + month + "/" + year + " " + time;
}

// Backend ko request bhejta hai.
// Agar bodyData diya to POST hoga, warna GET.
function callBackend(path, bodyData) {
  var options = {};

  if (bodyData) {
    options = {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(bodyData),
    };
  }

  return fetch(API_BASE + path, options).then(function (response) {
    return response.json().then(function (data) {
      if (!response.ok) {
        throw new Error(data.error || "Server me dikkat hai");
      }
      return data;
    });
  });
}

// Upar "Online / Server offline" dikhata hai
function showNetworkStatus(isOnline) {
  var label = get("networkStatus");

  if (isOnline) {
    label.textContent = "● Online";
    label.style.color = "";
  } else {
    label.textContent = "● Server offline";
    label.style.color = "#df5454";
  }
}


// ------------------------------------------------------------
// Slots dikhana
// ------------------------------------------------------------

var STATUS_NAMES = {
  available: "Available",
  reserved: "Reserved",
  occupied: "Occupied",
};

function showSlots(slotList) {
  var grid = get("slotGrid");
  grid.innerHTML = "";

  for (var i = 0; i < slotList.length; i++) {
    var slot = slotList[i];

    var button = document.createElement("button");
    button.type = "button";
    button.className = "slot " + slot.status;
    button.dataset.slotId = slot.id;

    if (slot.id === selectedSlot) {
      button.className = button.className + " selected";
    }

    // Sirf available slot par click ho sakta hai
    if (slot.status !== "available") {
      button.disabled = true;
    }

    button.innerHTML =
      '<span class="slot-id">Slot ' + slot.id + "</span>" +
      '<span class="slot-type">Car parking</span>' +
      '<span class="slot-status">' + STATUS_NAMES[slot.status] + "</span>";

    button.addEventListener("click", onSlotClick);
    grid.appendChild(button);
  }
}

function onSlotClick(event) {
  var button = event.currentTarget;
  selectedSlot = Number(button.dataset.slotId);

  get("slotInput").value = "Slot " + selectedSlot;

  // Sab se "selected" hatao, sirf is par lagao
  var allButtons = document.querySelectorAll(".slot");
  for (var i = 0; i < allButtons.length; i++) {
    allButtons[i].classList.remove("selected");
  }
  button.classList.add("selected");

  get("bookingSection").scrollIntoView({ behavior: "smooth" });
}

function loadSlots() {
  callBackend("/api/slots")
    .then(function (data) {
      showNetworkStatus(true);

      // Agar choose kiya hua slot kisi aur ne le liya, to selection hata do
      if (selectedSlot !== null) {
        for (var i = 0; i < data.slots.length; i++) {
          if (data.slots[i].id === selectedSlot && data.slots[i].status !== "available") {
            selectedSlot = null;
            get("slotInput").value = "";
          }
        }
      }

      showSlots(data.slots);
      get("availableCount").textContent = data.available;
      get("reservationCount").textContent = data.reserved_today;
    })
    .catch(function () {
      showNetworkStatus(false);
    });
}


// ------------------------------------------------------------
// Total amount
// ------------------------------------------------------------
function updateTotal() {
  var hours = Number(get("hoursInput").value);
  get("totalAmount").textContent = "₹" + hours * RATE_PER_HOUR;
}


// ------------------------------------------------------------
// Booking history
// ------------------------------------------------------------
function loadHistory(phone) {
  var box = get("historyList");

  callBackend("/api/bookings?phone=" + encodeURIComponent(phone))
    .then(function (data) {
      historyRows = data.bookings;

      if (historyRows.length === 0) {
        box.innerHTML = '<p class="muted">Is number par koi booking nahi mili.</p>';
        return;
      }

      var html = "";
      for (var i = 0; i < historyRows.length; i++) {
        var b = historyRows[i];
        html +=
          '<div class="history-card">' +
          "<div><strong>" + safeText(b.code) + " • Slot " + b.slot_id + "</strong>" +
          "<span>" + safeText(b.vehicle) + " • " + prettyTime(b.start) + " • " + b.hours + "h • ₹" + b.amount + "</span></div>" +
          '<span class="badge">' + safeText(b.status) + "</span>" +
          "</div>";
      }
      box.innerHTML = html;
    })
    .catch(function (error) {
      box.innerHTML = '<p class="muted">' + safeText(error.message) + "</p>";
    });
}

// History ko CSV file me download karta hai
function downloadCsv() {
  if (historyRows.length === 0) {
    alert("Pehle apna mobile number daalo taaki history aa jaye.");
    return;
  }

  var columns = ["code", "slot_id", "name", "phone", "vehicle", "start", "end", "hours", "amount", "pay_mode", "status"];
  var lines = [columns.join(",")];

  for (var i = 0; i < historyRows.length; i++) {
    var values = [];
    for (var j = 0; j < columns.length; j++) {
      values.push('"' + String(historyRows[i][columns[j]]) + '"');
    }
    lines.push(values.join(","));
  }

  var file = new Blob([lines.join("\n")], { type: "text/csv" });
  var link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = "parksmart-bookings.csv";
  link.click();
}


// ------------------------------------------------------------
// Booking form submit
// ------------------------------------------------------------
function onBookingSubmit(event) {
  event.preventDefault();   // page reload mat karo

  if (selectedSlot === null) {
    alert("Pehle upar se ek slot select karo.");
    return;
  }

  var payMode = "online_demo";
  if (get("offlineInput").checked) {
    payMode = "offline";
  }

  var booking = {
    slot: selectedSlot,
    name: get("nameInput").value,
    phone: get("phoneInput").value,
    vehicle: get("vehicleInput").value,
    date: get("dateInput").value,
    time: get("timeInput").value,
    hours: Number(get("hoursInput").value),
    pay_mode: payMode,
  };

  callBackend("/api/book", booking)
    .then(function (result) {
      localStorage.setItem("parksmart_phone", booking.phone);

      get("successText").textContent =
        "Slot " + result.slot + " • " + prettyTime(result.start) + " • ₹" + result.amount;
      get("bookingId").textContent = result.code;
      get("successModal").classList.remove("hidden");

      selectedSlot = null;
      get("slotInput").value = "";

      loadSlots();
      loadHistory(booking.phone);
    })
    .catch(function (error) {
      alert(error.message);
      loadSlots();
    });
}


// ------------------------------------------------------------
// Page khulte hi ye sab chalu karo
// ------------------------------------------------------------
function startApp() {
  // Aaj ki date aur abhi ka time form me pehle se bhar do
  var now = new Date();
  var year = now.getFullYear();
  var month = String(now.getMonth() + 1).padStart(2, "0");
  var day = String(now.getDate()).padStart(2, "0");
  var hour = String(now.getHours()).padStart(2, "0");
  var minute = String(now.getMinutes()).padStart(2, "0");

  get("dateInput").value = year + "-" + month + "-" + day;
  get("dateInput").min = year + "-" + month + "-" + day;
  get("timeInput").value = hour + ":" + minute;

  // Buttons aur form ko functions se jodo
  get("hoursInput").addEventListener("change", updateTotal);
  get("bookingForm").addEventListener("submit", onBookingSubmit);
  get("refreshBtn").addEventListener("click", loadSlots);
  get("exportBtn").addEventListener("click", downloadCsv);

  get("closeModal").addEventListener("click", function () {
    get("successModal").classList.add("hidden");
  });

  // Jab user 10 digit ka number likhe, uski history dikhao
  get("phoneInput").addEventListener("input", function (event) {
    var typed = event.target.value;
    if (typed.length === 10) {
      loadHistory(typed);
    }
  });

  updateTotal();
  loadSlots();

  // Har 5 second me slots dobara mangao (live status)
  setInterval(loadSlots, 5000);

  // Pichli baar ka number yaad ho to history dikha do
  var savedPhone = localStorage.getItem("parksmart_phone");
  if (savedPhone) {
    get("phoneInput").value = savedPhone;
    loadHistory(savedPhone);
  }
}

startApp();

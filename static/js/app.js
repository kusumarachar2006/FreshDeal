/**
 * FreshDeal UI Client Application Engine
 * Operational Year Matrix: 2026
 */

document.addEventListener("DOMContentLoaded", function () {
    initializeSearchEngine();
    initializeCategoryFilterWorkspace();
});

// ==============================================================================
// SEARCH AND WORKSPACE ENGINE
// ==============================================================================

function initializeSearchEngine() {
    const inputElement = document.getElementById("homeLiveSearch");
    if (!inputElement) return;

    inputElement.addEventListener("input", function (e) {
        const query = e.target.value.toLowerCase().trim();
        const nodes = document.querySelectorAll(".product-search-node");
        let visibleCount = 0;

        nodes.forEach(node => {
            const name = node.getAttribute("data-name") || "";
            const cat = node.getAttribute("data-category") || "";
            
            if (name.includes(query) || cat.includes(query)) {
                node.style.display = "block";
                node.classList.add("animate-fade-in");
                visibleCount++;
            } else {
                node.style.display = "none";
            }
        });

        const infoText = document.getElementById("productCountText");
        if (infoText) {
            infoText.textContent = `Displaying ${visibleCount} matching options`;
        }
    });
}

function initializeCategoryFilterWorkspace() {
    const filterInput = document.getElementById("categoryPanelFilterInput");
    if (!filterInput) return;

    filterInput.addEventListener("input", function (e) {
        const query = e.target.value.toLowerCase().trim();
        const items = document.querySelectorAll(".category-item-search-node");

        items.forEach(item => {
            const itemName = item.getAttribute("data-name") || "";
            if (itemName.includes(query)) {
                item.style.display = "block";
            } else {
                item.style.display = "none";
            }
        });
    });
}

// ==============================================================================
// ASYNCHRONOUS DATA WRAPPERS & ACTIONS
// ==============================================================================

function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
}

function executeWishlistToggle(buttonObj, productId) {
    const formData = new FormData();
    formData.append("product_id", productId);
    formData.append("action", "toggle");

    fetch("/wishlist", {
        method: "POST",
        headers: {
            "X-CSRFToken": getCsrfToken(),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    })
    .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    })
    .then(data => {
        const heartIcon = buttonObj.querySelector("i");
        if (data.status === "added") {
            buttonObj.classList.add("active");
            heartIcon.className = "fa-solid fa-heart text-danger animate-zoom-in";
        } else if (data.status === "removed") {
            buttonObj.classList.remove("active");
            heartIcon.className = "fa-regular fa-heart";
        }
    })
    .catch(err => console.error("Error committing wishlist payload:", err));
}

function submitModalTargetTracking(productId) {
    const targetPrice = document.getElementById("modalTargetPriceInput").value;
    if (targetPrice === "" || Number(targetPrice) < 0 || Number.isNaN(Number(targetPrice))) {
        alert("Please set a valid non-negative target threshold value.");
        return;
    }

    const formData = new FormData();
    formData.append("product_id", productId);
    formData.append("target_price", targetPrice);
    formData.append("action", "update_target");

    fetch("/wishlist", {
        method: "POST",
        headers: {
            "X-CSRFToken": getCsrfToken(),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    })
    .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    })
    .then(data => {
        // Dismiss structural modal instance safely via Bootstrap native API
        const modalEl = document.getElementById("watchlistTargetPriceModal");
        const modalInstance = bootstrap.Modal.getInstance(modalEl);
        if (modalInstance) modalInstance.hide();

        alert(data.status === "updated" ? "Target price updated successfully." : "Product added to your watchlist.");
        window.location.reload();
    })
    .catch(err => console.error("Critical error mapping tracking threshold:", err));
}

function updateWishlistTargetPrice(productId) {
    const input = document.getElementById(`targetInput-${productId}`);
    const targetPrice = input ? input.value : "";
    if (targetPrice === "" || Number(targetPrice) < 0 || Number.isNaN(Number(targetPrice))) {
        alert("Please enter a valid non-negative target price.");
        return;
    }

    const formData = new FormData();
    formData.append("product_id", productId);
    formData.append("target_price", targetPrice);
    formData.append("action", "update_target");

    fetch("/wishlist", {
        method: "POST",
        headers: {
            "X-CSRFToken": getCsrfToken(),
            "X-Requested-With": "XMLHttpRequest"
        },
        body: formData
    })
    .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    })
    .then(() => {
        window.location.reload();
    })
    .catch(err => console.error("Error updating wishlist target price:", err));
}

function toggleAlertState(wishlistId, buttonElement) {
    fetch(`/wishlist/toggle-alert/${wishlistId}`, {
        method: "POST",
        headers: {
            "X-CSRFToken": getCsrfToken(),
            "X-Requested-With": "XMLHttpRequest"
        }
    })
    .then(res => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
    })
    .then(data => {
        if (data.status === "success") {
            const badge = document.getElementById(`alertBadge-${wishlistId}`);
            const icon = buttonElement.querySelector("i");

            if (data.alerts_enabled) {
                badge.className = "badge bg-success-light text-success text-xxs px-2 py-1 mt-1";
                badge.textContent = "Active Alerts";
                icon.className = "fa-solid fa-bell-slash text-warning me-1";
            } else {
                badge.className = "badge bg-secondary-light text-muted text-xxs px-2 py-1 mt-1";
                badge.textContent = "Muted";
                icon.className = "fa-solid fa-bell text-success me-1";
            }
        }
    })
    .catch(err => console.error("Error setting system alert flags:", err));
}

// ==============================================================================
// HARDWARE LOCATION INTEGRATION AGENT
// ==============================================================================

function fetchGeoLocation() {
    const displayPill = document.getElementById("navLocationText");
    if (!navigator.geolocation) {
        alert("Spatial Geolocation API tracking is not supported by your browser infrastructure.");
        return;
    }

    displayPill.textContent = "Querying Location...";

    navigator.geolocation.getCurrentPosition(
        (position) => {
            const lat = position.coords.latitude;
            const lng = position.coords.longitude;
            
            // Query OpenStreetMap reverse geocoding to extract a user-readable address
            fetch(`https://nominatim.openstreetmap.org/reverse?format=json&lat=${lat}&lon=${lng}`)
            .then(res => res.json())
            .then(locationData => {
                const addressString = locationData.display_name || `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
                
                // Commit coordinated payloads back to local storage engine database
                return fetch("/update-location", {
                    method: "POST",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken(),
                        "X-Requested-With": "XMLHttpRequest"
                    },
                    body: JSON.stringify({
                        latitude: lat,
                        longitude: lng,
                        address: addressString
                    })
                }).then(res => {
                    if (!res.ok) throw new Error(`HTTP ${res.status}`);
                    return addressString;
                });
            })
            .then((synchronizedAddress) => {
                displayPill.textContent = synchronizedAddress;
                alert("Delivery spatial node markers synchronized successfully.");
                window.location.reload();
            })
            .catch(error => {
                console.error("Location resolution error:", error);
                displayPill.textContent = `${lat.toFixed(4)}, ${lng.toFixed(4)}`;
            });
        },
        (error) => {
            console.error("Hardware tracking permission dropped:", error);
            displayPill.textContent = "Access Denied";
            alert("Unable to grab hardware location telemetry. Verify peripheral access privileges.");
        },
        { enableHighAccuracy: true, timeout: 8000 }
    );
}
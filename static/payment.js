
document.addEventListener("DOMContentLoaded", () => {

    // Product prices in cents
    const PRODUCT_PRICES = {
        "Smoked Habanero": 1199,
        "Mango Scorpion": 1199,
        "Garlic Jalapeño": 1199,
        "Chipotle Honey": 1199,
        "3-Pack Sampler": 2999
    };

    // Marketing discount codes
    const PROMOTIONS = {
        SOCIAL10: {
            type: "percentage",
            value: 10,
            channel: "Paid Social"
        },
        CHELLE10: {
            type: "percentage",
            value: 10,
            channel: "Influencer Marketing"
        },
        FRIEND: {
            type: "percentage",
            value: 10,
            channel: "Word of Mouth"
        },
        MARKET5: {
            type: "fixed",
            value: 500,
            channel: "Farmers Market"
        }
    };

    // Codes created in the admin dashboard
    try {
        Object.assign(
            PROMOTIONS,
            JSON.parse(
                document.getElementById("custom-promotions")
                    .dataset.promotions || "{}"
            )
        );
    } catch (error) {
        console.error("Could not load custom promo codes.", error);
    }

    // Retrieve cart from the homepage
    let cart = [];

    try {
        const savedCart = JSON.parse(
            sessionStorage.getItem(
                "spend_and_pray_checkout_cart"
            ) || "[]"
        );

        if (Array.isArray(savedCart)) {
            cart = savedCart.filter(item =>
                item &&
                Object.hasOwn(PRODUCT_PRICES, item.name)
            );
        }
    } catch (error) {
        console.error("Unable to load cart:", error);
    }

    const orderItems =
        document.getElementById("order-items");

    const couponInput =
        document.getElementById("coupon-code");

    const couponMessage =
        document.getElementById("coupon-message");

    const paymentForm =
        document.getElementById("payment-form");

    const paymentMessage =
        document.getElementById("payment-message");

    const payButton =
        paymentForm.querySelector('button[type="submit"]');

    let subtotal = 0;
    let discount = 0;
    let appliedCoupon = "";

    // Convert cents to dollars
    function money(cents) {
        return "$" + (cents / 100).toFixed(2);
    }

    // Display actual cart products
    function displayCart() {

        orderItems.replaceChildren();
        subtotal = 0;

        if (cart.length === 0) {
            orderItems.textContent =
                "Your shopping cart is empty.";

            payButton.disabled = true;
            updateTotals();
            return;
        }

        const groupedProducts = new Map();

        cart.forEach(item => {
            groupedProducts.set(
                item.name,
                (groupedProducts.get(item.name) || 0) + 1
            );
        });

        groupedProducts.forEach((quantity, name) => {

            const price = PRODUCT_PRICES[name];
            const itemTotal = price * quantity;

            subtotal += itemTotal;

            const row = document.createElement("div");
            row.className = "summary-row";

            const productName =
                document.createElement("span");

            productName.textContent =
                `${name} × ${quantity}`;

            const productPrice =
                document.createElement("span");

            productPrice.textContent = money(itemTotal);

            row.append(productName, productPrice);
            orderItems.appendChild(row);
        });

        updateTotals();
    }

    // Update order summary
    function updateTotals() {

        const total = Math.max(0, subtotal - discount);

        document.getElementById("subtotal")
            .textContent = money(subtotal);

        document.getElementById("discount")
            .textContent = "-" + money(discount);

        document.getElementById("total")
            .textContent = money(total);

        payButton.textContent =
            "Place Order — " + money(total);
    }

    // Apply marketing coupon
    function applyCoupon(code, automatic = false) {

        code = code.trim().toUpperCase();

        discount = 0;
        appliedCoupon = "";

        if (!code) {
            couponMessage.textContent =
                "Enter a discount code.";

            couponMessage.style.color = "#64748b";
            updateTotals();
            return;
        }

        if (!Object.hasOwn(PROMOTIONS, code)) {

            couponMessage.textContent =
                "Invalid discount code.";

            couponMessage.style.color = "#dc2626";
            updateTotals();
            return;
        }

        if (cart.length === 0) {
            couponMessage.textContent =
                "Add products before applying a coupon.";

            updateTotals();
            return;
        }

        const promotion = PROMOTIONS[code];

        if (promotion.type === "percentage") {

            discount = Math.round(
                subtotal * promotion.value / 100
            );

        } else {

            discount = Math.min(
                subtotal,
                promotion.value
            );
        }

        appliedCoupon = code;
        couponInput.value = code;

        couponMessage.textContent = automatic
            ? `${code} automatically applied!`
            : `${code} applied successfully!`;

        couponMessage.style.color = "#15803d";

        updateTotals();
    }

    // Manual coupon application
    document.getElementById("apply-coupon")
        .addEventListener("click", () => {

            applyCoupon(couponInput.value);
        });

    // Remove previous discount when coupon is edited
    couponInput.addEventListener("input", () => {
        if (couponInput.value.trim().toUpperCase()
            !== appliedCoupon) {

            discount = 0;
            appliedCoupon = "";
            couponMessage.textContent = "";
            updateTotals();
        }
    });

    // Display cart when payment page opens
    displayCart();

    // Automatically apply marketing coupon
    const autoCode = couponInput.dataset.autoCode || "";

    if (autoCode && cart.length > 0) {
        applyCoupon(autoCode, true);
    }

    // Prevent submission until backend is connected
    
    // Submit order to Flask backend
    let orderCompleted = false;

    paymentForm.addEventListener("submit", async event => {

        event.preventDefault();

        if (orderCompleted || payButton.disabled) {
            return;
        }

        if (cart.length === 0) {
            paymentMessage.textContent =
                "Your shopping cart is empty.";

            paymentMessage.style.color = "#dc2626";
            return;
        }

        payButton.disabled = true;
        payButton.textContent = "Processing Order...";

        paymentMessage.textContent = "";

        try {

            const response = await fetch("/checkout", {
                method: "POST",

                headers: {
                    "Content-Type": "application/json"
                },

                
body: JSON.stringify({

    items: cart.map(item => ({
        name: item.name
    })),

    customer_name:
        document.getElementById("full-name").value.trim(),

    customer_email:
        document.getElementById("email").value.trim(),

    customer_phone:
        document.getElementById("phone").value.trim(),

    address_line1:
        document.getElementById("address").value.trim(),

    address_line2:
        document.getElementById("address-line2").value.trim(),

    city:
        document.getElementById("city").value.trim(),

    state:
        document.getElementById("state").value.trim(),

    zip_code:
        document.getElementById("zip").value.trim(),

    country:
        document.getElementById("country").value,

    promo_code: appliedCoupon,

    payment_method: document.querySelector(
        'input[name="method"]:checked'
    )?.value || "card",

    survey_source:
        sessionStorage.getItem(
            "spend_and_pray_survey_source"
        ) || null

})

            });

            const result = await response.json();

            if (!response.ok || !result.success) {
                throw new Error(
                    result.error || "Order failed."
                );
            }

            orderCompleted = true;

            // Remove completed cart
            sessionStorage.removeItem(
                "spend_and_pray_checkout_cart"
            );

            sessionStorage.removeItem(
                "spend_and_pray_survey_source"
            );

            cart = [];

            // Display successful order confirmation
            paymentMessage.style.color = "#15803d";
            paymentMessage.style.whiteSpace = "pre-line";

            paymentMessage.textContent =
                `Order placed successfully!\n` +
                `Order ID: #${result.order_id}\n` +
                `Subtotal: $${result.subtotal.toFixed(2)}\n` +
                `Discount: $${result.discount.toFixed(2)}\n` +
                `Total: $${result.total.toFixed(2)}`;

            payButton.textContent = "Order Confirmed ✓";

            couponInput.disabled = true;

            document.getElementById("apply-coupon")
                .disabled = true;

            paymentForm.querySelectorAll("input, select")
                .forEach(field => {
                    field.disabled = true;
                });

            document.querySelector(".steps").textContent =
                "Shopping Cart → Payment → Order Confirmed";

        } catch (error) {

            paymentMessage.textContent = error.message;
            paymentMessage.style.color = "#dc2626";

            payButton.disabled = false;

            updateTotals();
        }

    });


});

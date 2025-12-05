document.addEventListener("DOMContentLoaded", () => {


    //Variables from HTML.


    const table = document.getElementById("dataTable");
    const tableTitle = document.getElementById("tableTitle");

    const btnSql = document.getElementById("btnSql");
    const btnMongo = document.getElementById("btnMongo");
    const btnBoth = document.getElementById("btnBoth");
    const btnActivity = document.getElementById("btnActivity");
    const btnSuppliers = document.getElementById("btnSuppliers");

    const orderCustomerSelect = document.getElementById("orderCustomerSelect");
    const orderProductSelect = document.getElementById("orderProductSelect");
    const reviewCustomerSelect = document.getElementById("reviewCustomerSelect");
    const reviewProductSelect = document.getElementById("reviewProductSelect");

    const orderMessage = document.getElementById("orderMessage");
    const reviewMessage = document.getElementById("reviewMessage");



    //Async function to load customers and products.
    async function loadCustomersAndProducts() {
        //Merged customer from the routes.
        const custRes = await fetch("/api/customers/all");
        const customers = await custRes.json();

        //All products.
        const prodRes = await fetch("/api/products");
        const products = await prodRes.json();

        //Select.
        [orderCustomerSelect, reviewCustomerSelect].forEach(sel => sel.innerHTML = "");
        [orderProductSelect, reviewProductSelect].forEach(sel => sel.innerHTML = "");

        //Fill the customer selects.
        customers.forEach(c => {
            const label = `${c.name} (ID ${c.id}, ${c.city})`;
            const opt1 = new Option(label, c.id);
            const opt2 = new Option(label, c.id);
            orderCustomerSelect.add(opt1);
            reviewCustomerSelect.add(opt2);
        });

        //Fill the product selects.
        products.forEach(p => {
            const label = `${p.name} (ID ${p.id}, €${p.price})`;
            const opt1 = new Option(label, p.id);
            const opt2 = new Option(label, p.id);
            orderProductSelect.add(opt1);
            reviewProductSelect.add(opt2);
        });
    }

    //Call the function when page is loaded.
    loadCustomersAndProducts();

    //Order form
    const addOrderForm = document.getElementById("addOrderForm");
    //even when order form is filled.
    addOrderForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const customer_id = orderCustomerSelect.value;
        const product_id = orderProductSelect.value;
        const qty = document.getElementById("orderQty").value;

        //add the form
        const res = await fetch("/api/orders/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ customer_id, product_id, qty })
        });

        const data = await res.json();
        orderMessage.textContent = data.message || data.error || "Unknown response";

        //Refresh the activity view when new order is added.
        const actRes = await fetch("/api/activity/all");
        const actData = await actRes.json();
        tableTitle.textContent = "Customer Activity (Orders + Reviews)";
        renderActivity(actData);
    });

    //Add new review from
    const addReviewForm = document.getElementById("addReviewForm");

    //Same idea as in order form
    addReviewForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const customer_id = reviewCustomerSelect.value;
        const product_id = reviewProductSelect.value;
        const rating = document.getElementById("reviewRating").value;
        const text = document.getElementById("reviewText").value;

        const res = await fetch("/api/reviews/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ customer_id, product_id, rating, text })
        });

        const data = await res.json();
        reviewMessage.textContent = data.message || data.error || "Unknown response";

        // Refresh the acitivity view, when new review is added.
        const actRes = await fetch("/api/activity/all");
        const actData = await actRes.json();
        tableTitle.textContent = "Customer Activity (Orders + Reviews)";
        renderActivity(actData);
    });


    //See supliers.
   if (btnSuppliers) {
    btnSuppliers.addEventListener("click", () => {
        fetchData("/api/suppliers/all", "Suppliers (Merged)");
    });
}
    //Add deletion button to the table render.
    function renderTable(data) {
        if (!data || data.length === 0) {
            table.innerHTML = "<tr><td>No data</td></tr>";
            return;
        }

        let html = `
            <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>City</th>
                <th>Delete</th>
                <th>Update</th>
            </tr>
        `;

        data.forEach(item => {
        html += `
            <tr data-id="${item.id}">
                <td>${item.id}</td>
                <td class="editable" data-field="name">${item.name}</td>
                <td class="editable" data-field="email">${item.email}</td>
                <td class="editable" data-field="city">${item.city}</td>
                <td><button class="deleteBtn" data-id="${item.id}">Delete</button></td>
                <td><button class="updateBtn" data-id="${item.id}" disabled>Update</button></td>
            </tr>
        `;
    });

        table.innerHTML = html;
        //Helper functions
         enableEditing();
        attachDeleteHandlers();
        attachUpdateHandlers();

        //Add delete handler functions
document.querySelectorAll(".deleteBtn").forEach(btn => {
    btn.addEventListener("click", async () => {
        const id = btn.dataset.id;

        //Ensure the customer does have orders.
        const checkRes = await fetch(`/api/customers/has_orders/${id}`);
        const checkData = await checkRes.json();
        // if user has orders, then confirm
        if (checkData.hasOrders) {
            const confirmDelete = confirm(
                "This customer has orders. Delete customer AND all related orders?"
            );

            if (!confirmDelete) return;

            //If user confirms the deletion, delete with force.
            await fetch(`/api/customers/delete/${id}?force=true`, {
                method: "DELETE"
            });
        } 
        else {
            //If no orders, normal delete
            await fetch(`/api/customers/delete/${id}`, {
                method: "DELETE"
            });
        }

        //Reload the merged view after deletion.
        fetchData("/api/customers/all", "Merged Customers (Updated)");
    });
});
    }


//Function to render the activity view.
function renderActivity(data) {
    if (!data || data.length === 0) {
        table.innerHTML = "<tr><td>No activity</td></tr>";
        return;
    }

    let html = `
        <tr>
            <th>Customer</th>
            <th>Product</th>
            <th>Order Info</th>
            <th>Review Info</th>
        </tr>
    `;


    //Connect in the activity view.
    data.forEach(a => {
        const customerLabel = a.customer_name
            ? a.customer_name + " (ID " + a.customer_id + ")"
            : "Unknown (ID " + a.customer_id + ")";

        const productLabel = a.product_name
            ? a.product_name + " (ID " + a.product_id + ")"
            : "Product ID " + a.product_id;

        const orderInfo = a.order_info
            ? `Order ID: ${a.order_info.order_id}<br>
               Qty: ${a.order_info.amount}<br>
               Date: ${a.order_info.order_date}`
            : "—";

        const reviewInfo = a.review_info
            ? `Rating: ${a.review_info.rating} ★<br>${a.review_info.text}`
            : "—";

        html += `
            <tr>
                <td>${customerLabel}</td>
                <td>${productLabel}</td>
                <td>${orderInfo}</td>
                <td>${reviewInfo}</td>
            </tr>
        `;
    });

    table.innerHTML = html;
}


    //The async function, to fetch the data.
    async function fetchData(url, title) {
        tableTitle.textContent = title;
        const res = await fetch(url);
        const data = await res.json();
        renderTable(data);
    }


    //Helsinki DB.
    btnSql.addEventListener("click", () => {
        fetchData("/api/customers/sql", "Helsinki");
    });


    //Turku DB
    btnMongo.addEventListener("click", () => {
        fetchData("/api/customers/mongo", "Turku");
    });

    //Merged
    btnBoth.addEventListener("click", () => {
        fetchData("/api/customers/all", "Helsinki + Turku");
    });

    //Activity view.
    btnActivity.addEventListener("click", async () => {
    tableTitle.textContent = "Customer data (Orders + Reviews)";
    const res = await fetch("/api/activity/all");
    const data = await res.json();
    renderActivity(data);
});

    // Add form.
    const btnShowForm = document.getElementById("btnShowForm");
    const addForm = document.getElementById("addCustomerForm");
    const insertMessage = document.getElementById("insertMessage");

    btnShowForm.addEventListener("click", () => {
        addForm.style.display = addForm.style.display === "none" ? "block" : "none";
    });


    //Add new customer form.
    addForm.addEventListener("submit", async (e) => {
        e.preventDefault();

        const name = document.getElementById("custName").value;
        const email = document.getElementById("custEmail").value;
        const city = document.getElementById("custCity").value;

        const res = await fetch("/api/customers/add", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ name, email, city })
        });

        const data = await res.json();
        insertMessage.textContent = data.message;


        //Show updated view.
        fetchData("/api/customers/all", "Merged Customers (Updated)");
        addForm.reset();
        addForm.style.display = "none";
    });
});

//Function to start editing the user information.
function enableEditing() {
    document.querySelectorAll(".editable").forEach(cell => {
        cell.addEventListener("dblclick", () => {
            const original = cell.textContent;
            const row = cell.closest("tr");
            const updateBtn = row.querySelector(".updateBtn");

            const input = document.createElement("input");
            input.value = original;
            cell.textContent = "";
            cell.appendChild(input);
            input.focus();

            input.addEventListener("blur", () => {
                cell.textContent = input.value;
                updateBtn.disabled = false; 
            });
        });
    });
}




//The update handlers
function attachUpdateHandlers() {
    document.querySelectorAll(".updateBtn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const id = btn.dataset.id;
            const row = btn.closest("tr");

            const name = row.querySelector('[data-field="name"]').textContent;
            const email = row.querySelector('[data-field="email"]').textContent;
            const city = row.querySelector('[data-field="city"]').textContent;


            //Performing the update.
            const res = await fetch(`/api/customers/update/${id}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ name, email, city })
            });

            const data = await res.json();
            

            //Showing updated view.
            fetchData("/api/customers/all", "Merged Customers (Updated)");
        });
    });
}


//The deletion handlers.
function attachDeleteHandlers() {
    document.querySelectorAll(".deleteBtn").forEach(btn => {
        btn.addEventListener("click", async () => {
            const id = btn.dataset.id;

            const checkRes = await fetch(`/api/customers/has_orders/${id}`);
            const checkData = await checkRes.json();

            //The deletion operation.
            if (checkData.hasOrders) {
                const confirmDelete = confirm(
                    "This customer has orders. Delete customer AND all related orders?"
                );
                if (!confirmDelete) return;

                await fetch(`/api/customers/delete/${id}?force=true`, {
                    method: "DELETE",
                });
            } else {
                await fetch(`/api/customers/delete/${id}`, {
                    method: "DELETE"
                });
            }

            fetchData("/api/customers/all", "Merged Customers (Updated)");
        });
    });
}
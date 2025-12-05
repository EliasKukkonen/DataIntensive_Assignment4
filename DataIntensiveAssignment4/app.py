from flask import Flask, render_template, request, jsonify
import psycopg2
from psycopg2.extras import RealDictCursor
from pymongo import MongoClient

app = Flask(__name__)

#PostgreSQL
PG_CONFIG = {
    "host": "localhost",
    "dbname": "Helsinki",      
    "user": "postgres",       
    "password": "password",
    "port": 5432
}


def get_pg_connection():
    conn = psycopg2.connect(**PG_CONFIG)
    return conn


MONGO_URI = "mongodb://localhost:27017"
MONGO_DB_NAME = "Turku"   #MongoDB name

mongo_client = MongoClient(MONGO_URI)
mongo_db = mongo_client[MONGO_DB_NAME]

#Route
@app.route("/")
def index():
    return render_template("index.html", title="Flask")


#Get customers from the PostgreSQL
@app.route("/api/customers/sql")
def customers_sql():
    conn = get_pg_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor) #return as Python dictionary.
    cur.execute("SELECT id, name, email, city FROM customers ORDER BY id;")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


#Take customers from Mongo.-
@app.route("/api/customers/mongo")
def customers_mongo():

    raw_docs = list(mongo_db.customers.find({}))
    clean_list = []

    for d in raw_docs:
        #Skip all documents without _id
        if "_id" not in d:
            continue
        
        #Convert the id.
        try:
            cid = int(d["_id"])
        except:
            continue

        clean_list.append({
            "id": cid,
            "name": d.get("name", ""),
            "email": d.get("email", ""),
            "city": d.get("city", "")
        })

    return jsonify(clean_list)


#Fetch all, connect products, customers, reviews, orders.
@app.route("/api/activity/all")
def activity_all():
   
    conn = get_pg_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)


    cur.execute("SELECT id, name FROM customers;")
    sql_customers_rows = cur.fetchall()
    sql_customers = {row["id"]: row["name"] for row in sql_customers_rows}

   
    cur.execute("SELECT id, name FROM products;")
    products_rows = cur.fetchall()
    products = {row["id"]: row["name"] for row in products_rows}

    #Orders joined with products.
    cur.execute("""
        SELECT 
            o.id AS order_id,
            o.customer_id,
            o.product_id,
            p.name AS product_name,
            o.qty AS amount,
            o.order_date
        FROM orders o
        JOIN products p ON o.product_id = p.id
        ORDER BY o.id;
    """)
    sql_orders = cur.fetchall()

    cur.close()
    conn.close()

    #Load mongo customers.
    mongo_customers = {}
    for doc in mongo_db.customers.find({}, {"_id": 1, "name": 1}):
        try:
            cid = int(doc["_id"])
            mongo_customers[cid] = doc.get("name")
        except:
            continue
    #Customer name fetch
    def get_customer_name(cid: int):
        return sql_customers.get(cid) or mongo_customers.get(cid)

    # Build merged view
    merged = {} 

    #Add orders to merged view.
    for o in sql_orders:
        cid = o["customer_id"]
        pid = o["product_id"]
        key = (cid, pid)
    #Add to merged view.
        if key not in merged:
            merged[key] = {
                "customer_id": cid,
                "customer_name": get_customer_name(cid),
                "product_id": pid,
                "product_name": o["product_name"],
                "order_info": None,
                "review_info": None
            }
        #Order info
        merged[key]["order_info"] = {
            "order_id": o["order_id"],
            "amount": o["amount"],
            "order_date": str(o["order_date"])
        }

    #Add reviews from the MongoDB.
    mongo_reviews = list(mongo_db.reviews.find({}))


    #Go through the mongo reviews.
    for r in mongo_reviews:
        try:
            cid = int(r["customer_id"])
            pid = int(r["product_id"])
        except (KeyError, ValueError):
            continue

        key = (cid, pid)


        #Add to the merged view.
        if key not in merged:
            merged[key] = {
                "customer_id": cid,
                "customer_name": get_customer_name(cid),
                "product_id": pid,
                "product_name": products.get(pid),
                "order_info": None,
                "review_info": None
            }

        merged[key]["review_info"] = {
            "rating": r.get("rating"),
            "text": r.get("text") or r.get("comment", "")
        }

    #Return the merged view as a list.
    result = list(merged.values())
    result.sort(key=lambda x: (x["customer_name"] or "", x["product_name"] or ""))

    return jsonify(result)



#Helper function to fetch all suppliers.
@app.route("/api/suppliers/all")
def suppliers_all():
    #PostgreSQL all suppliers.
    conn = get_pg_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT id, name, country FROM suppliers ORDER BY id;")
    sql_rows = cur.fetchall()
    cur.close()
    conn.close()

    #Create dictionary
    sql_dict = {row["id"]: row for row in sql_rows}

    #MongoDB suppliers.
    mongo_docs = list(mongo_db.suppliers.find({}, {"_id": 1, "name": 1, "country": 1}))
    mongo_data = []
    for doc in mongo_docs:
        mongo_data.append({
            "id": int(doc["_id"]),
            "name": doc.get("name"),
            "country": doc.get("country")
        })

    #Create dictionary.
    mongo_dict = {doc["id"]: doc for doc in mongo_data}

    #Join both sql and mongo together.
    all_ids = sorted(set(sql_dict.keys()) | set(mongo_dict.keys()))

    merged = []
    #Merge
    for sid in all_ids:
        if sid in sql_dict:
            merged.append(sql_dict[sid])   
        else:
            merged.append(mongo_dict[sid])

    return jsonify(merged)


#Helper function to fetch all products.
@app.route("/api/products")
def products_all():
    conn = get_pg_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT id, name, price FROM products ORDER BY id;")
    rows = cur.fetchall()
    cur.close()
    conn.close()
    return jsonify(rows)


#Add a new order.
@app.route("/api/orders/add", methods=["POST"])
def add_order():
    #Order info is stored in the PostgeSQL.
    data = request.get_json()
    customer_id = data.get("customer_id")
    product_id = data.get("product_id")
    qty = data.get("qty")

    #Check fields.
    if not customer_id or not product_id or not qty:
        return jsonify({"error": "Missing fields"}), 400

    try:
        customer_id = int(customer_id)
        product_id = int(product_id)
        qty = int(qty)
    except ValueError:
        return jsonify({"error": "Invalid numeric values"}), 400

    #Check that customer is existing in DBs
    customer_exists = False

    conn = get_pg_connection()
    cur = conn.cursor()

    #Check for customer in PostreSQL
    cur.execute("SELECT 1 FROM customers WHERE id = %s;", (customer_id,))
    row = cur.fetchone()

    if row:
        customer_exists = True
    else:
        #Check mongoDB.
        mc = mongo_db.customers.find_one({"_id": customer_id})
        if mc:
            customer_exists = True

    #Error message
    if not customer_exists:
        cur.close()
        conn.close()
        return jsonify({"error": "Customer does not exist in SQL or Mongo"}), 400

    #Calculate next order ID.
    cur.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM orders;")
    next_id = cur.fetchone()[0]

    #Insert order with new ID.
    cur.execute("""
        INSERT INTO orders (id, customer_id, product_id, qty, order_date)
        VALUES (%s, %s, %s, %s, CURRENT_DATE);
    """, (next_id, customer_id, product_id, qty))

    conn.commit()
    cur.close()
    conn.close()

    return jsonify({"message": "Order created", "order_id": next_id})


#Add a new review.
@app.route("/api/reviews/add", methods=["POST"])
def add_review():
    #Reviews are stored in the MongoDB.
    data = request.get_json()
    customer_id = data.get("customer_id")
    product_id = data.get("product_id")
    rating = data.get("rating")
    text = data.get("text", "")

    #Check for fields.
    if not customer_id or not product_id or not rating:
        return jsonify({"error": "Missing fields"}), 400

    try:
        customer_id = int(customer_id)
        product_id = int(product_id)
        rating = int(rating)
    except ValueError:
        return jsonify({"error": "Invalid numeric values"}), 400

    # Generate the review in the mongoDB.
    max_doc = mongo_db.reviews.find_one(sort=[("_id", -1)])
    if max_doc:
        next_id = max_doc["_id"] + 1
    else:
        next_id = 1000

    mongo_db.reviews.insert_one({
        "_id": next_id,
        "customer_id": customer_id,
        "product_id": product_id,
        "rating": rating,
        "text": text
    })

    return jsonify({"message": "Review created", "review_id": next_id})


#Fetch all customers 
@app.route("/api/customers/all")
def customers_all():
    #Fetch all SQL customer.
    conn = get_pg_connection()
    cur = conn.cursor(cursor_factory=RealDictCursor)
    cur.execute("SELECT id, name, email, city FROM customers ORDER BY id;")
    sql_rows = cur.fetchall()
    cur.close()
    conn.close()
    #Create dictionary
    sql_dict = { row["id"]: row for row in sql_rows }

    #Fetch all MongoDB customers.
    mongo_docs = list(mongo_db.customers.find({}, {"_id": 1, "name": 1, "email": 1, "city": 1}))
    mongo_data = []
    for doc in mongo_docs:
        mongo_data.append({
            "id": int(doc["_id"]),
            "name": doc.get("name"),
            "email": doc.get("email"),
            "city": doc.get("city")
        })

    #Create dictionary
    mongo_dict = { doc["id"]: doc for doc in mongo_data }

    #Join all ids
    all_ids = set(sql_dict.keys()) | set(mongo_dict.keys())

    merged = []

    for cid in sorted(all_ids):

        if cid in sql_dict:
            #Postgre
            merged.append(sql_dict[cid])
        else:
            #MongoDB.
            merged.append(mongo_dict[cid])

    return jsonify(merged)

#Add new customer route.
@app.route("/api/customers/add", methods=["POST"])
def add_customer():
    data = request.get_json()
    name = data.get("name")
    email = data.get("email")
    city = data.get("city")

    #Check input
    if not name or not email or not city:
        return jsonify({"error": "Missing fields"}), 400

    # DB logic to in which DB the customer is inserted:
    #If city is starting from A-M then to Helsinki DB. (Helsinki users are having IDs 1-1000)
    #If city is starting from M-Ö then to Turku DB. (Turku users are having IDs 1001-infinity)

    first_letter = city.strip().lower()[0]
    #Check letter.
    if first_letter < "n":  
        # Insert into PostgreSQL
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO customers (name, email, city) VALUES (%s, %s, %s) RETURNING id;",
            (name, email, city)
        )
        new_id = cur.fetchone()[0]
        conn.commit()
        cur.close()
        conn.close()

        return jsonify({"message": "Inserted into DB", "id": new_id})

    else:
        #Check other letters insert into Turku.
        max_doc = mongo_db.customers.find_one(
            {"_id": {"$gte": 1000}},
            sort=[("_id", -1)]
            )

        if max_doc:
            next_id = max_doc["_id"] + 1
        else:
            next_id = 1000

        mongo_db.customers.insert_one({
        "_id": next_id,
        "name": name,
        "email": email,
        "city": city
    })

        return jsonify({"message": "Inserted into DB", "id": next_id})
    

@app.route("/api/customers/delete/<int:customer_id>", methods=["DELETE"])
def delete_customer(customer_id):
    force = request.args.get("force", "false").lower() == "true"

    
    conn = get_pg_connection()
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM orders WHERE customer_id = %s;", (customer_id,))
    order_count = cur.fetchone()[0]

    #If customer has orders check
    if order_count > 0 and not force:
        cur.close()
        conn.close()
        return jsonify({
            "error": "Customer has orders. Confirmation required.",
            "requiresConfirmation": True
        }), 400


    if force and order_count > 0:
        cur.execute("DELETE FROM orders WHERE customer_id = %s;", (customer_id,))
        conn.commit()

    cur.close()
    conn.close()


    mongo_db.reviews.delete_many({"customer_id": customer_id})



    #SQL customer
    if customer_id < 1000:
        conn2 = get_pg_connection()
        cur2 = conn2.cursor()
        cur2.execute("DELETE FROM customers WHERE id = %s RETURNING id;", (customer_id,))
        deleted = cur2.fetchone()
        conn2.commit()
        cur2.close()
        conn2.close()

        if deleted:
            return jsonify({
                "message": "Customer deleted (SQL) with orders and reviews cleaned up if any",
                "id": customer_id
            })
        else:
            return jsonify({"error": "Customer not found in SQL"}), 404

    #Mongo Customer
    else:
        result = mongo_db.customers.delete_one({"_id": customer_id})

        if result.deleted_count > 0:
            return jsonify({
                "message": "Customer deleted (Mongo) with orders and reviews cleaned up if any",
                "id": customer_id
            })
        else:
            return jsonify({"error": "Customer not found in MongoDB"}), 404
        


#Check for the orders.
@app.route("/api/customers/has_orders/<int:customer_id>")
def has_orders(customer_id):
    conn = get_pg_connection()
    cur = conn.cursor()
    #Select from postgreSQL.
    cur.execute("SELECT COUNT(*) FROM orders WHERE customer_id = %s;", (customer_id,))
    count = cur.fetchone()[0]
    cur.close()
    conn.close()

    return jsonify({"hasOrders": count > 0})



#Route to update a customer.
@app.route("/api/customers/update/<int:customer_id>", methods=["PUT"])
def update_customer(customer_id):
    #Get the names.
    data = request.get_json()
    name = data.get("name")
    email = data.get("email")
    city = data.get("city")

    #If there is no name email or city, report missing field.
    if not name or not email or not city:
        return jsonify({"error": "Missing fields"}), 400

    # SQL customers (ID < 1000)
    #Determine to put customer into PostgreSQL
    if customer_id < 1000:
        conn = get_pg_connection()
        cur = conn.cursor()
        cur.execute("""
            UPDATE customers
            SET name = %s, email = %s, city = %s
            WHERE id = %s
            RETURNING id;
        """, (name, email, city, customer_id))

        updated = cur.fetchone()
        conn.commit()
        cur.close()
        conn.close()

        if updated:
            return jsonify({"message": "Updated in SQL"})
        return jsonify({"error": "Customer not found"}), 404

    # MongoDB customers (ID >= 1000)
    #Determine to put new customers to the NoSQL if ID is over 1000.
    else:
        result = mongo_db.customers.update_one(
            {"_id": customer_id},
            {"$set": {"name": name, "email": email, "city": city}}
        )

        if result.modified_count > 0:
            return jsonify({"message": "Updated in MongoDB"})
        return jsonify({"error": "Customer not found"}), 404



if __name__ == "__main__":
    app.run(debug=True)
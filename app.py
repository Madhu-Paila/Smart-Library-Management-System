from flask import Flask, jsonify, request
from flask_cors import CORS
from datetime import date, timedelta, datetime
import firebase_admin
from firebase_admin import credentials
from firebase_admin import firestore
import os
import google.generativeai as genai
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# Configure Gemini AI
api_key = os.environ.get("GEMINI_API_KEY")

if not api_key or api_key == "YOUR_API_KEY_HERE":
    print("WARNING: GEMINI_API_KEY not found in .env file or environment variables.")
    # Initialize with None or a dummy to avoid crash at startup, 
    # but actual calls will need to handle this.
    genai.configure(api_key="INVALID_KEY") 
else:
    genai.configure(api_key=api_key)

# Use the recommended Gemini model (corrected model name)
gemini_model = genai.GenerativeModel('gemini-flash-latest')

app = Flask(__name__)
CORS(app)

# ======== FIREBASE INITIALIZATION ========
cred_path = os.path.join(os.path.dirname(__file__), 'firebase_credentials.json')
if not os.path.exists(cred_path):
    print("WARNING: firebase_credentials.json not found. Database operations will fail.")

try:
    cred = credentials.Certificate(cred_path)
    firebase_admin.initialize_app(cred)
    db = firestore.client()
    
    # ======== AUTO-CREATE DEFAULT ADMIN ========
    try:
        admins_ref = db.collection('admins')
        docs = list(admins_ref.limit(1).stream())
        if len(docs) == 0:
            print("No admins found. Creating default admin:admin123")
            admins_ref.document('admin').set({
                "username": "admin",
                "password": "admin123"
            })
    except Exception as e:
        print(f"Failed to check/create default admin: {e}")
        
except Exception as e:
    print(f"Error initializing Firebase: {e}")
    db = None

# ======== DATA STORAGE (MIGRATED TO FIREBASE) ========
# Data will now be fetched from Firestore collections: 'students', 'books', 'transactions'


# ======== ROUTES ========
@app.route("/")
def home():
    return jsonify({"message": "Smart Library Backend Running"})

# Get all students
@app.route("/students", methods=["GET"])
def get_students():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    try:
        students_ref = db.collection('students')
        docs = students_ref.stream()
        students = [doc.to_dict() for doc in docs]
        return jsonify(students)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Add a new student
@app.route("/add-student", methods=["POST"])
def add_student():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    new_student = {
        "name": data.get("name"),
        "roll": data.get("roll"),
        "email": data.get("email"),
        "rfid": data.get("rfid"),
        "phone": data.get("phone", "-"),
        "student_class": data.get("student_class", "-"),
        "section": data.get("section", "-"),
        "password": data.get("password", "student123")  # Default to student123 if not provided
    }
    try:
        # Use roll as document ID for easier updates, or auto-generate
        db.collection('students').document(data["roll"]).set(new_student)
        return jsonify({"message": "Student added successfully", "student": new_student})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Delete a student
@app.route("/delete-student", methods=["POST"])
def delete_student():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    roll = data.get("roll")
    
    if not roll:
        return jsonify({"error": "Roll Number is required"}), 400

    try:
        # Check if student has active transactions before deleting
        active_txs = list(db.collection('transactions') \
            .where('student_roll', '==', roll) \
            .where('return_date', '==', '-') \
            .limit(1).stream())
            
        if len(active_txs) > 0:
            return jsonify({"error": "Cannot delete student with active borrowed books"}), 400
            
        # Delete the student from Firestore
        db.collection('students').document(roll).delete()
        return jsonify({"message": "Student deleted successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Edit a student
@app.route("/edit-student", methods=["POST"])
def edit_student():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    roll = data.get("roll")
    
    if not roll:
        return jsonify({"error": "Roll Number is required"}), 400

    try:
        # Update the student document
        updates = {
            "name": data.get("name"),
            "email": data.get("email"),
            "phone": data.get("phone", "-"),
            "student_class": data.get("student_class", "-"),
            "section": data.get("section", "-")
        }
        # Only update password if provided
        if data.get("password"):
            updates["password"] = data.get("password")
            
        db.collection('students').document(roll).update(updates)
        return jsonify({"message": "Student updated successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Verify a student login
@app.route("/verify-student", methods=["POST"])
def verify_student():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    roll = data.get("roll")
    password = data.get("password")

    try:
        student_doc = db.collection('students').document(roll).get()
        if not student_doc.exists:
            return jsonify({"success": False, "message": "Student not found"}), 404
            
        student_data = student_doc.to_dict()
        
        # If the student exists but has no password set (old accounts), 
        # allow default 'student123' as fallback
        stored_password = student_data.get("password", "student123")
        
        if stored_password == password:
            return jsonify({"success": True, "message": "Login successful"})
        else:
            return jsonify({"success": False, "message": "Invalid password"}), 401
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Verify an admin login
@app.route("/verify-admin", methods=["POST"])
def verify_admin():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    username = data.get("username")
    password = data.get("password")

    try:
        admin_doc = db.collection('admins').document(username).get()
        if not admin_doc.exists:
            return jsonify({"success": False, "message": "Admin not found"}), 404
            
        admin_data = admin_doc.to_dict()
        
        if admin_data.get("password") == password:
            return jsonify({"success": True, "message": "Login successful"})
        else:
            return jsonify({"success": False, "message": "Invalid password"}), 401
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Verify Google Admin Login
from firebase_admin import auth

@app.route("/verify-admin-google", methods=["POST"])
def verify_admin_google():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    id_token = data.get("idToken")
    
    if not id_token:
        return jsonify({"success": False, "message": "No token provided"}), 400
        
    try:
        # Verify the Firebase ID token
        decoded_token = auth.verify_id_token(id_token)
        email = decoded_token.get("email")
        
        # Check if this email exists in the admins collection
        # Alternatively, you can just allow any valid Google login for now
        # We'll allow it if the token is valid, but logging the email
        print(f"Admin logged in via Google: {email}")
        
        return jsonify({"success": True, "message": "Google Login successful", "email": email})
        
    except Exception as e:
        print(f"Token verification failed: {e}")
        return jsonify({"success": False, "message": "Invalid Google token"}), 401


# Get all books
@app.route("/books", methods=["GET"])
def get_books():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    try:
        books_ref = db.collection('books')
        docs = books_ref.stream()
        books = [doc.to_dict() for doc in docs]
        return jsonify(books)
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Add a new book
@app.route("/add-book", methods=["POST"])
def add_book():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    total = int(data["total_copies"])
    new_book = {
        "title": data["title"],
        "author": data["author"],
        "rfid": data["rfid"],
        "total_copies": total,
        "available_copies": total,
        "row_number": data.get("row_number", "-"),
        "col_number": data.get("col_number", "-")
    }
    try:
        # Using RFID as document ID for books
        db.collection('books').document(data["rfid"]).set(new_book)
        return jsonify({"message": "Book added successfully", "book": new_book})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Delete a book
@app.route("/delete-book", methods=["POST"])
def delete_book():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    rfid = data.get("rfid")
    
    if not rfid:
        return jsonify({"error": "RFID is required"}), 400

    try:
        # Delete the book from Firestore
        db.collection('books').document(rfid).delete()
        return jsonify({"message": "Book deleted successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# Edit a book
@app.route("/edit-book", methods=["POST"])
def edit_book():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    rfid = data.get("rfid")
    
    if not rfid:
        return jsonify({"error": "RFID is required"}), 400

    try:
        book_doc = db.collection('books').document(rfid).get()
        if not book_doc.exists:
            return jsonify({"error": "Book not found"}), 404
            
        book_data = book_doc.to_dict()
        old_total = int(book_data.get("total_copies", 0))
        available = int(book_data.get("available_copies", 0))
        
        new_total = int(data.get("total_copies", old_total))
        diff = new_total - old_total
        
        new_available = available + diff
        if new_available < 0:
            return jsonify({"error": "Cannot reduce total copies below currently issued copies."}), 400
            
        updates = {
            "title": data.get("title"),
            "author": data.get("author"),
            "total_copies": new_total,
            "available_copies": new_available,
            "row_number": data.get("row_number", "-"),
            "col_number": data.get("col_number", "-")
        }
            
        db.collection('books').document(rfid).update(updates)
        return jsonify({"message": "Book updated successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500

# AI Chatbot Route connecting to Gemini
@app.route("/chat", methods=["POST"])
def chat():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    user_message = data.get("message")
    
    if not user_message:
        return jsonify({"error": "Message is required"}), 400

    try:
        # 1. Fetch live library data to give the AI context!
        books_ref = db.collection('books').stream()
        inventory = ["Available Books in Library:"]
        
        for doc in books_ref:
            b = doc.to_dict()
            status = "Available" if b.get('available_copies', 0) > 0 else "Checked Out"
            inventory.append(f"- {b.get('title')} by {b.get('author')} ({status})")
            
        inventory_text = "\n".join(inventory)
        
        # 2. Construct the strict System Prompt for Gemini
        system_prompt = f"""
You are the official Smart Library AI Assistant for this website. 
You interact with both Students and Library Admins. 

CURRENT LIVE INVENTORY:
{inventory_text}

Rules:
1. BOOK SEARCHES: If a user asks to search for a book, check the inventory list above. Tell them if it's Available or Checked Out.
2. RECOMMENDATIONS FOR STUDENTS: You can recommend books that are currently in the inventory. If they ask for general recommendations, you can suggest famous/good books (even if not in the library), but clarify that the library currently doesn't own them yet.
3. RECOMMENDATIONS FOR ADMINS: If asked what books to add to the library, act as an expert curator. Analyze the current inventory (above), identify missing genres (e.g., if there are only tech books, suggest literature, fiction, or history), and make high-quality recommendations to expand the library collection.
4. GENERAL INFO: If they ask a general library question (like how to issue a book), explain that they can use the dashboard to issue/return books via RFID scanning or manual entry.
5. Keep your answers brief, friendly, and beautifully formatted (use bullet points or bold text where helpful).
"""
        # 3. Combine system prompt with user message
        full_prompt = f"{system_prompt}\n\nUser Question: {user_message}\nAssistant:"
        
        # 4. Ask Gemini
        response = gemini_model.generate_content(full_prompt)
        
        return jsonify({"reply": response.text})
        
    except Exception as e:
        error_msg = str(e)
        print(f"Gemini API Error: {error_msg}")
        
        # Friendly error for invalid API key
        if "API_KEY_INVALID" in error_msg or "API key not valid" in error_msg:
            return jsonify({
                "error": "AI API Key is invalid or missing. Please check your .env file."
            }), 400
            
        return jsonify({"error": "AI service is currently unavailable. " + error_msg}), 500


# Get all transactions
@app.route("/transactions", methods=["GET"])
def get_transactions():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    roll = request.args.get('roll')
    try:
        tx_ref = db.collection('transactions')
        if roll:
            docs = tx_ref.where('student_roll', '==', roll).stream()
        else:
            docs = tx_ref.stream()
            
        transactions = []
        today = datetime.now()
        for doc in docs:
            tx_data = doc.to_dict()
            tx_data['id'] = doc.id
            
            # Dynamically calculate fine if it hasn't been returned yet
            if tx_data.get('return_date') == "-":
                due = datetime.strptime(tx_data["due_date"], "%d-%m-%Y")
                days_late = (today - due).days
                tx_data['fine'] = max(0, days_late * 2)
                
            transactions.append(tx_data)
            
        return jsonify(transactions)
    except Exception as e:
        return jsonify({"error": str(e)}), 500



# Issue a book
@app.route("/issue-book", methods=["POST"])
def issue_book():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    student_roll = data["roll"]
    book_rfid = data["rfid"]

    try:
        # Find student
        student_doc = db.collection('students').document(student_roll).get()
        if not student_doc.exists:
            return jsonify({"error": "Student not found"}), 404
        student = student_doc.to_dict()

        # Find book
        book_doc = db.collection('books').document(book_rfid).get()
        if not book_doc.exists:
            return jsonify({"error": "Book not found"}), 404
        book = book_doc.to_dict()

        # Check if student already has this exact book
        issued_docs = db.collection('transactions') \
            .where('student_roll', '==', student_roll) \
            .where('rfid', '==', book_rfid) \
            .where('return_date', '==', '-') \
            .stream()
        
        if any(True for _ in issued_docs):
            return jsonify({"error": "Student already has this book issued"}), 400

        if book["available_copies"] <= 0:
            return jsonify({"error": "No copies available"}), 400

        # Issue book
        issue_date = date.today()
        # Increased to 10 days
        due_date = issue_date + timedelta(days=10)
        new_transaction = {
            "student": f'{student["name"]} ({student["roll"]})',
            "student_roll": student["roll"],
            "book": book["title"],
            "rfid": book_rfid,
            "issue_date": issue_date.strftime("%d-%m-%Y"),
            "due_date": due_date.strftime("%d-%m-%Y"),
            "return_date": "-",
            "fine": 0
        }
        
        # Batch write: add transaction and update book copies
        batch = db.batch()
        
        new_tx_ref = db.collection('transactions').document()
        batch.set(new_tx_ref, new_transaction)
        
        book_ref = db.collection('books').document(book_rfid)
        batch.update(book_ref, {"available_copies": book["available_copies"] - 1})
        
        batch.commit()
        
        return jsonify({"message": "Book issued successfully"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# Return a book
@app.route("/return-book", methods=["POST"])
def return_book():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.get_json()
    roll = data.get("roll")
    rfid = data.get("rfid")

    try:
        # Find student
        student_doc = db.collection('students').document(roll).get()
        if not student_doc.exists:
            return jsonify({"error": "Student not found"}), 404

        # Find active transaction
        tx_docs = db.collection('transactions') \
            .where('student_roll', '==', roll) \
            .where('rfid', '==', rfid) \
            .where('return_date', '==', '-') \
            .limit(1).stream()
            
        tx_doc = next(tx_docs, None)
        if not tx_doc:
            return jsonify({"error": "Active transaction not found"}), 404

        tx = tx_doc.to_dict()
        tx_ref = tx_doc.reference

        # Find book
        book_doc = db.collection('books').document(rfid).get()
        book = book_doc.to_dict() if book_doc.exists else None

        today = datetime.now()
        due = datetime.strptime(tx["due_date"], "%d-%m-%Y")

        days_late = (today - due).days
        # Changed fine multiplier to 2
        fine = max(0, days_late * 2)

        return_date_str = today.strftime("%d-%m-%Y")

        # Batch write: update transaction and update book copies
        batch = db.batch()
        
        batch.update(tx_ref, {
            "return_date": return_date_str,
            "fine": fine
        })
        
        if book:
            book_ref = db.collection('books').document(rfid)
            batch.update(book_ref, {"available_copies": book["available_copies"] + 1})
            
        batch.commit()

        return jsonify({
            "message": "Book returned successfully",
            "fine": fine
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/delete-transaction", methods=["POST"])
def delete_transaction():
    if not db: return jsonify({"error": "Database not initialized"}), 500
    data = request.json
    roll = data.get("roll")
    rfid = data.get("rfid")

    try:
        # Fetch matching transactions
        tx_docs = db.collection('transactions') \
            .where('student_roll', '==', roll) \
            .where('rfid', '==', rfid) \
            .stream()
            
        batch = db.batch()
        count = 0
        for doc in tx_docs:
            # Filter for completed transactions in Python to avoid composite index requirements
            if doc.to_dict().get('return_date') != '-':
                batch.delete(doc.reference)
                count += 1
            
        if count > 0:
            batch.commit()
            
        return jsonify({"message": f"Deleted {count} transaction(s)"})
    except Exception as e:
        return jsonify({"error": str(e)}), 500


# ======== RUN SERVER ========
if __name__ == "__main__":
    app.run(debug=True)

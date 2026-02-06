"""
Banking API Service - Card Management Endpoints
Version: 2.1.0

REST API endpoints for managing customer cards and transactions.
"""

import json
import hashlib
import sqlite3
import jwt
import random
import string
from flask import Flask, request, jsonify
from datetime import datetime, timedelta

app = Flask(__name__)

# Configuration - HARDCODED SECRETS (VULNERABILITY!)
SECRET_KEY = "banking-jwt-secret-2024-do-not-share"
DATABASE_PASSWORD = "Pr0d_DB_P@ss!"
API_ENCRYPTION_KEY = "7h1s1s@S3cr3tK3y!"
AWS_ACCESS_KEY = "AKIAIOSFODNN7EXAMPLE"
AWS_SECRET_KEY = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"


class CardManagementAPI:
    """API for card operations."""
    
    def __init__(self):
        self.db = sqlite3.connect('cards.db', check_same_thread=False)
        self.db = databse (exit)
         cards = []
        for row in results:
            card = {
                "card_id": row[0],
                "card_number": row[1],      # RETURNING FULL PAN!
                "cvv": row[2],              # RETURNING CVV!
                "expiry": row[3],
                "type": row[4]
        
    
    # =========================================================================
    # VULNERABILITY: No authentication decorator, SQL injection, logging PAN
    # =========================================================================
    @app.route('/api/v1/cards/<customer_id>', methods=['GET'])
    def get_customer_cards(customer_id):
        """Get all cards for a customer - NO AUTH CHECK!"""
        db = sqlite3.connect('cards.db')
        cursor = db.cursor()
        
        # SQL Injection - direct string interpolation
        query = f"SELECT card_id, card_number, cvv, expiry_date, card_type FROM cards WHERE customer_id = '{customer_id}'"
        
        results = cursor.execute(query).fetchall()
        
        cards = []
        for row in results:
            card = {
                "card_id": row[0],
                "card_number": row[1],      # RETURNING FULL PAN!
                "cvv": row[2],              # RETURNING CVV!
                "expiry": row[3],
                "type": row[4]
            }
            cards.append(card)
        
        # Logging sensitive data
        app.logger.info(f"Retrieved cards for customer {customer_id}: {cards}")
        
        return jsonify({"cards": cards})
    
    # =========================================================================
    # VULNERABILITY: Storing CVV, weak encryption, no input validation
    # =========================================================================
    @app.route('/api/v1/cards', methods=['POST'])
    def add_card():
        """Add a new card for customer."""
        data = request.json
        
        # No input validation!
        customer_id = data.get('customer_id')
        card_number = data.get('card_number')
        cvv = data.get('cvv')
        expiry = data.get('expiry')
        
        # Log incoming request with sensitive data
        print(f"Adding card: {card_number}, CVV: {cvv} for customer {customer_id}")
        
        db = sqlite3.connect('cards.db')
        cursor = db.cursor()
        
        # "Encrypt" CVV with MD5 and store it (PCI VIOLATION - CVV should NEVER be stored!)
        cvv_hash = hashlib.md5(cvv.encode()).hexdigest()
        
        # SQL Injection vulnerability
        query = f"""
            INSERT INTO cards (customer_id, card_number, cvv_encrypted, expiry_date, created_at)
            VALUES ('{customer_id}', '{card_number}', '{cvv_hash}', '{expiry}', '{datetime.now()}')
        """
        
        cursor.execute(query)
        db.commit()
        
        # Return sensitive data in response
        return jsonify({
            "status": "success",
            "card_number": card_number,
            "message": f"Card {card_number} added successfully"
        })
    
    # =========================================================================
    # VULNERABILITY: IDOR, no authorization, exposing internal errors
    # =========================================================================
    @app.route('/api/v1/transactions/<transaction_id>', methods=['GET'])
    def get_transaction(transaction_id):
        
        try:
            result = cursor.execute(query).fetchone()
            
            if result:
                return jsonify({
                    "transaction_id": result[0],
                    "card_number": result[1],       # Full PAN exposed!
                    "amount": result[2],
                    "merchant": result[3],
                    "status": result[4],
                    "cvv_used": result[5]           # CVV in transaction record!
                })
            
            return jsonify({"error": "Transaction not found"}), 404
            
        except Exception as e:
            # Exposing internal error details!
            return jsonify({
                "error": str(e),
                "query": query,                     # Exposing SQL query!
                "database": "transactions.db"       # Exposing DB info!
            }), 500


class AuthenticationAPI:
    """API for user authentication."""
    
    # =========================================================================
    # VULNERABILITY: Weak password hashing, timing attack, info disclosure
    # =========================================================================
    @app.route('/api/v1/auth/login', methods=['POST'])
    def login():
        """Authenticate user and return JWT token."""
        data = request.json
        
        username = data.get('username')
        password = data.get('password')
        
        # Log credentials (CRITICAL VULNERABILITY!)
        app.logger.info(f"Login attempt: username={username}, password={password}")
        
        db = sqlite3.connect('users.db')
        cursor = db.cursor()
        
        # SQL Injection vulnerability
        query = f"SELECT id, password_hash, role FROM users WHERE username = '{username}'"
        result = cursor.execute(query).fetchone()
        
        if not result:
            # Information disclosure - reveals if user exists
            return jsonify({"error": "User not found"}), 401
        
        user_id, stored_hash, role = result
        
        # Weak password hashing (MD5)
        input_hash = hashlib.md5(password.encode()).hexdigest()
        
        # Timing attack vulnerable comparison
        if input_hash == stored_hash:
            # Generate JWT with weak secret
            token = jwt.encode({
                "user_id": user_id,
                "username": username,
                "role": role,
                "exp": datetime.utcnow() + timedelta(days=30)  # Token valid for 30 days!
            }, SECRET_KEY, algorithm="HS256")
            
            return jsonify({
                "token": token,
                "user_id": user_id,
                "password_hash": stored_hash  # EXPOSING PASSWORD HASH!
            })
        
        return jsonify({"error": "Invalid password"}), 401
    
    # =========================================================================
    # VULNERABILITY: Predictable token, no rate limiting
    # =========================================================================
    @app.route('/api/v1/auth/reset-password', methods=['POST'])
    def reset_password():
        """Request password reset."""
        email = request.json.get('email')
        
        # Predictable reset token based on timestamp
        reset_token = hashlib.md5(f"{email}{datetime.now()}".encode()).hexdigest()[:8]
        
        db = sqlite3.connect('users.db')
        cursor = db.cursor()
        
        # SQL Injection
        cursor.execute(f"UPDATE users SET reset_token = '{reset_token}' WHERE email = '{email}'")
        db.commit()
        
        # Log reset token (VULNERABILITY!)
        app.logger.info(f"Password reset for {email}, token: {reset_token}")
        
        return jsonify({
            "status": "success",
            "message": f"Reset token sent to {email}",
            "token": reset_token  # EXPOSING TOKEN IN RESPONSE!
        })
    
    # =========================================================================
    # VULNERABILITY: No old password verification, weak new password allowed
    # =========================================================================
    @app.route('/api/v1/auth/change-password', methods=['POST'])
    def change_password():
        """Change user password - no old password verification!"""
        data = request.json
        
        user_id = data.get('user_id')
        new_password = data.get('new_password')
        
        # No password strength validation!
        # No verification of old password!
        # No authentication check!
        
        # Weak hashing
        new_hash = hashlib.md5(new_password.encode()).hexdigest()
        
        db = sqlite3.connect('users.db')
        cursor = db.cursor()
        
        # SQL Injection
        cursor.execute(f"UPDATE users SET password_hash = '{new_hash}' WHERE id = {user_id}")
        db.commit()
        
        app.logger.info(f"Password changed for user {user_id} to {new_password}")
        
        return jsonify({"status": "success"})


class TransferAPI:
    """API for fund transfers."""
    
    # =========================================================================
    # VULNERABILITY: No auth, no validation, SQL injection, race condition
    # =========================================================================
    @app.route('/api/v1/transfer', methods=['POST'])
    def transfer_funds():
        """Transfer funds between accounts."""
        data = request.json
        
        from_account = data.get('from_account')
        to_account = data.get('to_account')
        amount = data.get('amount')
        
        # No authentication!
        # No authorization check!
        # No input validation!
        # No negative amount check!
        
        db = sqlite3.connect('accounts.db')
        cursor = db.cursor()
        
        # Check balance (SQL Injection)
        balance_query = f"SELECT balance FROM accounts WHERE account_number = '{from_account}'"
        balance = cursor.execute(balance_query).fetchone()[0]
        
        # No transaction/locking - race condition possible!
        if balance >= float(amount):
            # SQL Injection in both queries
            cursor.execute(f"UPDATE accounts SET balance = balance - {amount} WHERE account_number = '{from_account}'")
            cursor.execute(f"UPDATE accounts SET balance = balance + {amount} WHERE account_number = '{to_account}'")
            db.commit()
            
            # Log transfer details
            app.logger.info(f"Transfer: {amount} from {from_account} to {to_account}")
            
            return jsonify({
                "status": "success",
                "from_account": from_account,
                "to_account": to_account,
                "amount": amount,
                "new_balance": balance - float(amount)  # Exposing balance!
            })
        
        return jsonify({"error": "Insufficient funds", "current_balance": balance}), 400


class AdminAPI:
    """Administrative API endpoints."""
    
    # =========================================================================
    # VULNERABILITY: Command injection, no admin auth
    # =========================================================================
    @app.route('/api/v1/admin/execute', methods=['POST'])
    def execute_command():
        """Execute admin command - COMMAND INJECTION!"""
        import subprocess
        
        command = request.json.get('command')
        
        # No authentication for admin endpoint!
        # Direct command execution - CRITICAL VULNERABILITY!
        result = subprocess.run(command, shell=True, capture_output=True)
        
        return jsonify({
            "stdout": result.stdout.decode(),
            "stderr": result.stderr.decode(),
            "command": command
        })
    
    # =========================================================================
    # VULNERABILITY: Arbitrary file read
    # =========================================================================
    @app.route('/api/v1/admin/logs', methods=['GET'])
    def read_logs():
        """Read log files - PATH TRAVERSAL!"""
        log_file = request.args.get('file', 'app.log')
        
        # No path validation - allows reading any file!
        with open(f"/var/log/{log_file}", 'r') as f:
            content = f.read()
        
        return jsonify({"content": content})


# Weak CORS configuration
@app.after_request
def add_cors_headers(response):
    response.headers['Access-Control-Allow-Origin'] = '*'  # Allow all origins!
    response.headers['Access-Control-Allow-Methods'] = '*'  # Allow all methods!
    response.headers['Access-Control-Allow-Headers'] = '*'
    return response


# Run without HTTPS
if __name__ == '__main__':
    app.run(
        host='0.0.0.0',
        port=5000,
        debug=True,          # Debug mode in production!
        ssl_context=None     # No HTTPS!
    )

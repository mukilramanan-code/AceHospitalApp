from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager
from flask_bcrypt import Bcrypt

# Initialize extensions
db = SQLAlchemy()
bcrypt = Bcrypt()
login_manager = LoginManager()
login_manager.login_view = 'main.login' 
login_manager.login_message_category = 'info'

def create_app():
    app = Flask(__name__)

    # Secret key for sessions (use a long random string in production)
    app.config['SECRET_KEY'] = 'your_secret_key_here'

    # SQLite database setup
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///hospital.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

   
    db.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)

    from app import models

    from app import routes
    app.register_blueprint(routes.main)

    return app

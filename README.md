# ☕ Coffee Machine Store Application

A **premium, production-ready** web application for coffee store operations, built with Flask and modern web technologies. Features a stunning glassmorphism design with smooth animations, real product images, and a comprehensive POS system for both customers and administrators.

---

## Table of Contents
- [Overview](#overview)
- [Features](#features)
- [Architecture](#architecture)
- [Installation](#installation)
- [Usage](#usage)
- [API Documentation](#api-documentation)
- [Project Structure](#project-structure)
- [Deployment](#deployment)
- [Original Console Version](#original-console-version)

---

## Overview

This is a **premium full-stack web application** designed for coffee stores to manage operations, process orders, and track inventory. The application features:

- **🎨 Premium Design**: Glassmorphism effects, smooth animations, and modern UI/UX
- **🛒 POS System**: Professional point-of-sale interface with shopping cart functionality
- **📸 Real Images**: High-quality product images from Unsplash for all menu items
- **☕ Diverse Menu**: Coffee, tea, and snacks with category filtering
- **💳 Multiple Payment Methods**: Coins, cash, and card payment options
- **🧾 Receipt Generation**: Printable receipts with order details
- **📊 Admin Dashboard**: Comprehensive management tools with premium styling
- **🔌 RESTful API**: Clean API design for extensibility
- **💾 Database Persistence**: SQLite database (easily upgradeable to PostgreSQL)
- **📜 Transaction History**: Complete audit trail of all orders and payments
- **⚡ Real-time Inventory**: Automatic inventory tracking and low-stock detection

---

## Features

### Customer Features
- **🛍️ Shopping Cart**: Add multiple items, adjust quantities, and manage orders
- **🔍 Search & Filter**: Search menu items and filter by category (Coffee, Tea, Snacks)
- **📸 Visual Menu**: Real product images for all items (20+ menu items)
- **💳 Payment Options**: 
  - Coins (quarters, dimes, nickels, pennies)
  - Cash (with change calculation)
  - Card (instant processing)
- **🧾 Receipt Printing**: Generate and print detailed receipts after payment
- **✨ Premium UI**: Glassmorphism design with smooth animations and hover effects
- **📱 Responsive Design**: Works seamlessly on desktop, tablet, and mobile
- **⚡ Real-time Updates**: Instant availability checking and inventory updates

### Admin Features
- **📊 Dashboard Statistics**: Today's revenue, order count, and all-time statistics with visual cards
- **📦 Inventory Management**: Add resources, view current levels, track usage with intuitive controls
- **🍽️ Menu Management**: Create, edit, delete, and toggle availability of menu items with categories
- **📜 Transaction History**: View all orders with detailed payment information in a searchable table
- **📈 Sales Reports**: Generate reports by date range with item-level breakdowns
- **🎨 Premium Design**: Matching glassmorphism design with smooth animations
- **⚙️ Real-time Updates**: Instant updates across all admin panels

### Technical Features
- **🏗️ RESTful API Architecture**: Clean, extensible API design
- **💾 Database Models**: Proper constraints, relationships, and data validation
- **🔧 Service Layer**: Business logic separation for maintainability
- **🛡️ Error Handling**: Comprehensive error handling and validation
- **📱 Responsive Design**: Mobile-first approach with breakpoints
- **✨ Modern UI**: 
  - Glassmorphism effects with backdrop blur
  - Smooth CSS animations and transitions
  - Custom scrollbars with gradient styling
  - Hover effects and micro-interactions
  - Staggered entrance animations
- **🖼️ Image Integration**: Dynamic image loading from Unsplash with fallback support
- **🎯 Category System**: Organized menu with coffee, tea, and snack categories

---

## Architecture

The application follows clean architecture principles:

```
┌─────────────────┐
│   Templates     │  (Frontend UI)
│   (HTML/CSS/JS) │
└────────┬────────┘
         │
┌────────▼────────┐
│   Routes        │  (API Endpoints)
│   (Flask)       │
└────────┬────────┘
         │
┌────────▼────────┐
│   Services      │  (Business Logic)
│   (Order/Inv)   │
└────────┬────────┘
         │
┌────────▼────────┐
│   Models        │  (Database)
│   (SQLAlchemy)  │
└─────────────────┘
```

### Key Components

- **Models** (`app/models.py`): Database schema with MenuItem, Inventory, and Transaction models
- **Services** (`app/services.py`): Business logic layer (OrderService, InventoryService, ReportService)
- **Routes** (`app/routes.py`): RESTful API endpoints and web routes
- **Frontend**: Modern JavaScript with modular design (app.js, order.js, admin.js)

---

## Installation

### Prerequisites
- Python 3.8 or higher
- pip (Python package manager)

### Steps

1. **Clone the repository** (if applicable):
   ```bash
   git clone <repository-url>
   cd Coffee_Machine
   ```

2. **Create a virtual environment** (recommended):
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Set environment variables** (optional):
   ```bash
   export SECRET_KEY='your-secret-key-here'
   export DATABASE_URL='sqlite:///coffee_machine.db'  # Default
   export FLASK_DEBUG=True  # For development
   ```

5. **Run the application**:
   ```bash
   python run.py
   ```

6. **Access the application**:
   - 🛒 **Customer POS Interface**: http://localhost:8080/
   - ⚙️ **Admin Dashboard**: http://localhost:8080/admin
   - 🔌 **API Base**: http://localhost:8080/api
   
   **Note**: Default port is **8080** to avoid conflicts with macOS AirPlay Receiver. To use a different port, set the `PORT` environment variable or modify `run.py`.

---

## Usage

### For Customers

1. **Navigate to the home page** (http://localhost:8080/)
2. **Browse the menu**: 
   - Use the search bar to find specific items
   - Filter by category (All Items, Coffee, Tea, Snacks)
   - View high-quality product images
3. **Add items to cart**: Click the "+ Add" button on any menu item
4. **Manage your cart**:
   - Adjust quantities with +/- buttons
   - Remove items if needed
   - View subtotal, tax, and total
5. **Enter customer details** (optional):
   - Customer name
   - Table number
   - Order type (Dine In / Take Away)
6. **Process payment**:
   - Choose payment method (Coins, Cash, or Card)
   - Enter payment amount
   - Complete the transaction
7. **Print receipt**: View and print your order receipt

### For Store Administrators

1. Navigate to `/admin`
2. **View Dashboard**: See today's stats and all-time revenue
3. **Manage Inventory**: Add water, milk, and coffee resources
4. **Manage Menu**: Add, edit, or remove menu items
5. **View Transactions**: Review order history and payment details

---

## API Documentation

### Customer Endpoints

#### `GET /api/menu`
Get all available menu items.

**Response:**
```json
{
  "success": true,
  "data": [
    {
      "id": 1,
      "name": "latte",
      "water": 200,
      "milk": 150,
      "coffee": 24,
      "cost": 2.5,
      "is_available": true
    }
  ]
}
```

#### `GET /api/menu/<item_id>/check`
Check if a menu item can be made with current inventory.

#### `POST /api/order`
Create a new order.

**Request:**
```json
{
  "menu_item_id": 1,
  "amount_paid": 3.0,
  "payment_method": "coins"
}
```

**Response:**
```json
{
  "success": true,
  "data": {
    "id": 1,
    "menu_item": "latte",
    "amount_paid": 3.0,
    "change_given": 0.5,
    "status": "completed"
  },
  "message": "Order completed! Change: $0.50"
}
```

### Admin Endpoints

#### `GET /api/reports/dashboard`
Get dashboard statistics.

#### `GET /api/inventory`
Get current inventory levels.

#### `POST /api/inventory/add`
Add resources to inventory.

**Request:**
```json
{
  "water": 100,
  "milk": 50,
  "coffee": 25
}
```

#### `GET /api/admin/menu`
Get all menu items (including unavailable).

#### `POST /api/admin/menu`
Create a new menu item.

#### `PUT /api/admin/menu/<item_id>`
Update a menu item.

#### `DELETE /api/admin/menu/<item_id>`
Delete a menu item.

#### `GET /api/transactions`
Get recent transactions.

---

## Project Structure

```
Coffee_Machine/
├── app/
│   ├── __init__.py          # Flask app factory
│   ├── models.py            # Database models
│   ├── routes.py            # API and web routes
│   └── services.py          # Business logic layer
├── static/
│   ├── css/
│   │   ├── style.css        # Premium POS styling with glassmorphism
│   │   └── admin.css        # Premium admin dashboard styling
│   └── js/
│       ├── app.js           # Core utilities and API client
│       ├── order.js         # Customer ordering and cart management
│       └── admin.js         # Admin dashboard functionality
├── templates/
│   ├── base.html            # Base template
│   ├── index.html           # Customer interface
│   └── admin.html           # Admin dashboard
├── run.py                   # Web application entry point
├── requirements.txt         # Python dependencies
└── README.md               # This file
```

---

## Deployment

### Production Considerations

1. **Database**: Switch to PostgreSQL for production:
   ```bash
   export DATABASE_URL='postgresql://user:pass@localhost/coffee_machine'
   ```

2. **Secret Key**: Use a strong, random secret key:
   ```python
   import secrets
   secrets.token_hex(32)
   ```

3. **WSGI Server**: Use Gunicorn or uWSGI:
   ```bash
   pip install gunicorn
   gunicorn -w 4 -b 0.0.0.0:5000 run:app
   ```

4. **Environment Variables**: Set in production environment:
   - `SECRET_KEY`: Strong random key
   - `DATABASE_URL`: Production database URL
   - `FLASK_DEBUG`: Set to `False`

5. **Reverse Proxy**: Use Nginx or Apache as reverse proxy

6. **HTTPS**: Configure SSL/TLS certificates

### Docker Deployment (Optional)

Create a `Dockerfile`:
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 5000
CMD ["gunicorn", "-w", "4", "-b", "0.0.0.0:5000", "run:app"]
```

---

## Menu Items

The application comes with **20+ pre-configured menu items**:

### Coffee (8 items)
- Latte, Espresso, Cappuccino, Americano
- Mocha, Flat White, Macchiato, Iced Coffee

### Tea (6 items)
- Green Tea, Black Tea, Chai Latte
- Earl Grey, Herbal Tea, Iced Tea

### Snacks (6 items)
- Croissant, Muffin, Bagel
- Cookie, Sandwich, Brownie

All items include:
- High-quality images from Unsplash
- Category-specific styling
- Ingredient requirements
- Customizable pricing

---

## Design Features

### Premium UI/UX
- **Glassmorphism**: Frosted glass effects with backdrop blur
- **Smooth Animations**: CSS transitions and keyframe animations
- **Micro-interactions**: Hover effects, button ripples, card lifts
- **Custom Scrollbars**: Gradient-styled scrollbars
- **Staggered Animations**: Sequential fade-in for menu items
- **Shimmer Effects**: Animated highlights on cards and buttons

### Color Scheme
- **Warm Coffee Palette**: Rich browns, gold accents, cream tones
- **Category Colors**: 
  - Coffee: Brown gradients
  - Tea: Green gradients
  - Snacks: Beige gradients

### Responsive Design
- Mobile-first approach
- Breakpoints for tablet and desktop
- Touch-friendly interface
- Optimized for all screen sizes

---

## Contributing

Contributions are welcome! To contribute:

1. Fork the repository
2. Create a feature branch: `git checkout -b feature-name`
3. Commit your changes: `git commit -m "Add feature"`
4. Push to the branch: `git push origin feature-name`
5. Submit a pull request

---

## License

This project is open source and available for use.

---

## Screenshots & Features

### Customer POS Interface
- Modern two-column layout (Menu | Cart)
- Category tabs with active states
- Search functionality
- Shopping cart with quantity controls
- Multiple payment methods
- Receipt generation and printing

### Admin Dashboard
- Dashboard statistics cards
- Inventory management with visual cards
- Menu management with category support
- Transaction history table
- Premium glassmorphism design

### Design Highlights
- ✨ Glassmorphism effects throughout
- 🎨 Warm, coffee-inspired color palette
- 🖼️ Real product images from Unsplash
- 📱 Fully responsive design
- ⚡ Smooth animations and transitions
- 🎯 Intuitive user experience

---

## Support

For issues or questions, please open an issue in the repository.

---

## Changelog

### Latest Updates
- ✅ Premium glassmorphism design
- ✅ Real product images from Unsplash
- ✅ Tea and snack categories added
- ✅ Shopping cart functionality
- ✅ Multiple payment methods (coins, cash, card)
- ✅ Receipt printing feature
- ✅ Enhanced animations and micro-interactions
- ✅ Custom scrollbars and visual polish
- ✅ Admin dashboard redesign
- ✅ Category filtering system

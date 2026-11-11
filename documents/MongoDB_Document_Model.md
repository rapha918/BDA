# Document Model — MongoDB

## 1. Collections

The MongoDB model consists of four collections:

- `customers`: Stores customer information.
- `products`: Stores product information, including description and stock.
- `invoices`: Stores general invoice information, including customer, country and date.
- `orders`: Stores the items associated with each invoice.

## 2. Document Relationships

- **Customers – Invoices:** Each invoice references a customer through `customer_id`.
- **Invoices – Orders:** Both documents are associated through `invoice_no`, sharing the same identifier.
- **Orders – Items:** Order items are embedded within the `orders` document using an array.
- **Items – Products:** Each item references a product through `stock_code`.

## 3. Collection Structure

### Customers

```text
customers
 └── _id: Number
```

### Products

```text
products
 ├── _id: String
 ├── description: String
 └── stock: Integer
```

### Invoices

```text
invoices
 ├── _id: String
 ├── customer_id: Number
 ├── country: String
 └── invoice_date: Date
```

### Orders

```text
orders
 ├── _id: String
 └── items: Array
      ├── stock_code: String
      ├── quantity: Integer
      └── unit_price: Decimal128
```

## 4. Document Model Diagram

```mermaid
flowchart TB
    C["CUSTOMERS<br/>_id: customer_id"]
    P["PRODUCTS<br/>_id: stock_code<br/>description<br/>stock"]
    I["INVOICES<br/>_id: invoice_no<br/>customer_id<br/>country<br/>invoice_date"]
    O["ORDERS<br/>_id: invoice_no<br/>items: Array"]
    E["EMBEDDED ITEMS<br/>stock_code<br/>quantity<br/>unit_price"]

    C -.->|"customer_id reference"| I
    I -.->|"same invoice_no (1:1)"| O
    O -->|"embedded items"| E
    E -.->|"stock_code reference"| P
```
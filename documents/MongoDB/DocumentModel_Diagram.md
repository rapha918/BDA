### Document Model Optimized

```mermaid
erDiagram
    CUSTOMERS {
        int _id PK
        string name
        int location_id "ref: locations._id"
    }

    LOCATIONS {
        int _id PK
        string city
        decimal latitude
        decimal longitude
        int country_id "ref: countries._id"
    }

    COUNTRIES {
        int _id PK
        string name
    }

    ORDERS {
        string _id PK
        date order_date
        boolean canceled
        int customer_id "ref: customers._id"
        int country_id "ref: countries._id"
        int total_items
        Decimal128 total_amount
    }

    ORDER_LINES {
        int _id PK
        string order_id "ref: orders._id"
        string stock_code "ref: products._id"
        int quantity
        Decimal128 unit_price
    }

    PRODUCTS {
        string _id PK
        string description
        int stock
    }

    INVOICES {
        string _id PK
        string order_id "ref: orders._id"
        date invoice_date
        Decimal128 total_amount
    }

    CUSTOMERS ||--o{ ORDERS : "places"
    LOCATIONS ||--o{ CUSTOMERS : "identifies"
    COUNTRIES ||--o{ LOCATIONS : "contains"
    COUNTRIES ||--o{ ORDERS : "associated with"
    ORDERS ||--|{ ORDER_LINES : "contains"
    PRODUCTS ||--o{ ORDER_LINES : "referenced by"
    ORDERS ||--|| INVOICES : "generates"
```
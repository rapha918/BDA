### Document Model Optimized

```mermaid
erDiagram
    USERS {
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
        string country "denormalized"
        object user "embedded: { user_id, name, location_id }"
        array items "embedded ORDER_ITEM[]"
        object invoice "embedded: { code, created_at }"
        int total_items "computed"
        Decimal128 total_amount "computed"
    }

    PRODUCTS {
        string _id PK
        string description
        int stock
        Decimal128 current_price
    }

    ORDER_ITEM {
        string product_id "ref: products._id"
        string description "denormalized"
        int quantity
        Decimal128 unit_price
    }

    USERS ||--o{ ORDERS : "places"
    LOCATIONS ||--o{ USERS : "identifies"
    COUNTRIES ||--o{ LOCATIONS : "contains"
    ORDERS ||--o{ ORDER_ITEM : "embeds"
    PRODUCTS ||--o{ ORDER_ITEM : "referenced by stock_code"
```
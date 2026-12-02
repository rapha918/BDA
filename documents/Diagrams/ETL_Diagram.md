### ETL (Extract, Transform, Load)

```mermaid
flowchart TD

    subgraph EXTRACT["1. EXTRACT"]
        A["Online Retail.csv <br/> 541.409"]
        B["Names.xlsx <br/> 18.239"]
        C["World Cities.csv <br/> 44.961"]
    end

    A --> X
    B --> X
    C --> X

    subgraph Inspect["2. CLEAN"]
        Y["Remove nulls, empty values and duplicates"]
        X["clean_data.py"]
    end

    X --> Y
    X --> Z

    subgraph Clean["3. INSPECT"]
        W["Check the relations between the 3 datasets..."]
        Z["inspect_data.py"]
    end

    Z --> W
    Z --> G

    subgraph TRANSFORM["4. PREPARE DATA"]
        G["prepare_data.py"]
        D["Online Retail<br/><br/>Remove placeholder customer<br/>Remove bad debt adjustments<br/>Remove invalid prices and quantities<br/>Remove duplicates<br/>Select 100,000 lines"]
        E["Names<br/><br/>Select 4,372 names (number of unique costumers ids that exist in the Online Retail dataset)"]
        F["World Cities<br/><br/>Normalize country names<br/>Keep relevant countries<br/>Remove invalid locations<br/>Select cities for each country"]
    end

    G --> D
    G --> E
    G --> F
    G --> P

    subgraph Preparation["5. PREPARE FILES"]
        P["prepare_files.py"]
        H["countries.csv <br/> 1"]
        I["locations.csv <br/> 1"]
        J["users.csv <br/> 1"]
        K["products.csv <br/> 1"]
        L["orders.csv <br/> 1"]
        M["invoices.csv <br/> 1"]
        N["order_lines.csv <br/> 1"]
    end

    P --> H
    P --> I
    P --> J
    P --> K
    P --> L
    P --> M
    P --> N

    subgraph LOAD["6. LOAD "]
        U["load_mysql.py<br/>load_mongodb.py"]
    end

    H --> U
    I --> U
    J --> U
    K --> U
    L --> U
    M --> U
    N --> U
```
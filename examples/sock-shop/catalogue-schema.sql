-- Catalogue Database schema (MySQL) for the Sock Shop Catalogue Service.

CREATE TABLE sock (
    id          VARCHAR(40) PRIMARY KEY,
    name        VARCHAR(20),
    description VARCHAR(200),
    price       FLOAT,
    count       INT,
    image_url_1 VARCHAR(40),
    image_url_2 VARCHAR(40)
);

CREATE TABLE tag (
    tag_id INT PRIMARY KEY AUTO_INCREMENT,
    name   VARCHAR(20)
);

CREATE TABLE sock_tag (
    sock_id VARCHAR(40),
    tag_id  INT,
    PRIMARY KEY (sock_id, tag_id),
    FOREIGN KEY (sock_id) REFERENCES sock (id),
    FOREIGN KEY (tag_id) REFERENCES tag (tag_id)
);

CREATE TABLE autor (
    id_autor SERIAL PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL
);

CREATE TABLE libro (
    id_libro SERIAL PRIMARY KY,
    titulo VARCHAR(120) NOT NULL,
    isbn CHAR(13) NOT NULL UNIQUE,
    publicado DATE
);

CREATE TABLE libro_autor (
    id_libro INT REFERENCES libro(id_libro),
    id_autor INT REFERENCES autor(id),
    PRIMARY KEY (id_libro, id_autor)
);

CREATE TABLE ejemplar (
    id_ejemplar SERIAL PRIMARY KEY,
    id_libro INT NOT NULL REFERENCES libro(id_libro),
    estado VARCHAR(12) NOT NULL CHECK (estado IN ('DISPONIBLE', 'PRESTADO', 'BAJA'))
);

CREATE TABLE socio (
    id_socio SERIAL PRIMARY KEY,
    nombre VARCHAR(80) NOT NULL
    correo VARCHAR(120) NOT NULL UNIQUE,
    alta TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE prestamo (
    id_prestamo SERIAL PRIMARY KEY,
    id_ejemplar INT NOT NULL REFERENCES ejemplar(id_ejemplar),
    id_socio INT NOT NULL REFERENCES socio(id_socio),
    fecha_prestamo DATE NOT NULL,
    fecha_devolucion DATE,
    CHECK (fecha_devolucion >= fecha_prestamo)
);

CREATE TABLE multa (
    id_multa SERIAL PRIMARY KEY,
    id_prestamo INT NOT NULL REFERENCES prestamo(id_prestamo),
    valor NUMERIC(10,2) NOT NULL CHECK (valor > 0)
);

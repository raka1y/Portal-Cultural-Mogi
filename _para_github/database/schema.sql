-- =====================================================
-- Portal Cultural e Comunitário de Mogi das Cruzes
-- Script de criação do banco de dados
-- =====================================================

CREATE DATABASE IF NOT EXISTS portal_cultural_mogi
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE portal_cultural_mogi;

-- -----------------------------------------------------
-- Usuários (comuns e organizadores)
-- A senha guarda o HASH gerado pelo Python (Werkzeug), nunca a senha pura
-- -----------------------------------------------------
CREATE TABLE usuarios (
  id INT AUTO_INCREMENT PRIMARY KEY,
  nome VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  senha VARCHAR(255) NOT NULL,
  tipo ENUM('comum', 'organizador') NOT NULL DEFAULT 'comum',
  tipo_organizador VARCHAR(40) NULL,
  sobre TEXT NULL,
  criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- -----------------------------------------------------
-- Categorias dos eventos
-- -----------------------------------------------------
CREATE TABLE categorias (
  id INT AUTO_INCREMENT PRIMARY KEY,
  nome VARCHAR(60) NOT NULL UNIQUE
);

-- -----------------------------------------------------
-- Eventos
-- latitude/longitude serão usadas na integração com o Google Maps
-- -----------------------------------------------------
CREATE TABLE eventos (
  id INT AUTO_INCREMENT PRIMARY KEY,
  titulo VARCHAR(150) NOT NULL,
  descricao TEXT NOT NULL,
  data_evento DATE NOT NULL,
  horario TIME NOT NULL,
  endereco VARCHAR(255) NOT NULL,
  bairro VARCHAR(100),
  latitude DECIMAL(10, 8),
  longitude DECIMAL(11, 8),
  gratuito TINYINT(1) NOT NULL DEFAULT 1,
  preco DECIMAL(8, 2) DEFAULT NULL,
  imagem VARCHAR(255),
  id_categoria INT NOT NULL,
  id_organizador INT NOT NULL,
  criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (id_categoria) REFERENCES categorias(id),
  FOREIGN KEY (id_organizador) REFERENCES usuarios(id) ON DELETE CASCADE
);

-- -----------------------------------------------------
-- Tipos de acessibilidade e relação com os eventos
-- (um evento pode ter várias acessibilidades)
-- -----------------------------------------------------
CREATE TABLE acessibilidades (
  id INT AUTO_INCREMENT PRIMARY KEY,
  nome VARCHAR(80) NOT NULL UNIQUE
);

CREATE TABLE evento_acessibilidade (
  id_evento INT NOT NULL,
  id_acessibilidade INT NOT NULL,
  PRIMARY KEY (id_evento, id_acessibilidade),
  FOREIGN KEY (id_evento) REFERENCES eventos(id) ON DELETE CASCADE,
  FOREIGN KEY (id_acessibilidade) REFERENCES acessibilidades(id) ON DELETE CASCADE
);

-- -----------------------------------------------------
-- Avaliações (base para a aba de destaques)
-- Cada usuário avalia um evento apenas uma vez
-- -----------------------------------------------------
CREATE TABLE avaliacoes (
  id INT AUTO_INCREMENT PRIMARY KEY,
  id_evento INT NOT NULL,
  id_usuario INT NOT NULL,
  nota TINYINT NOT NULL CHECK (nota BETWEEN 1 AND 5),
  comentario TEXT,
  criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE (id_evento, id_usuario),
  FOREIGN KEY (id_evento) REFERENCES eventos(id) ON DELETE CASCADE,
  FOREIGN KEY (id_usuario) REFERENCES usuarios(id) ON DELETE CASCADE
);

-- -----------------------------------------------------
-- Dados iniciais
-- -----------------------------------------------------
INSERT INTO categorias (nome) VALUES
  ('Feira artesanal'),
  ('Show'),
  ('Teatro'),
  ('Oficina infantil'),
  ('Festival independente'),
  ('Exposição'),
  ('Evento educativo'),
  ('Evento comunitário');

INSERT INTO acessibilidades (nome) VALUES
  ('Rampa de acesso'),
  ('Banheiro adaptado'),
  ('Intérprete de Libras'),
  ('Piso tátil'),
  ('Vaga para cadeirante');
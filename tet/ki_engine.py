"""Bibliotheksfreier Lernkern: Tensor-Autograd, Layer, Transformer-Bausteine und Runtime."""

import json
import math
import random
import struct
import wave
from urllib.request import urlopen
from html.parser import HTMLParser
from pathlib import Path



def _product(shape):
    result = 1
    for size in shape:
        result *= size
    return result


class Tensor:
    def __init__(self, data, shape=None, requires_grad=False, parents=(), backward=None):
        if isinstance(data, Tensor):
            original = data
            data = original.data[:]
            shape = original.shape
        elif shape is not None and data and isinstance(data[0], (list, tuple)):
            data = [value for row in data for value in row]
        if shape is None:
            if isinstance(data, (int, float)):
                data, shape = [float(data)], ()
            elif data and isinstance(data[0], (list, tuple)):
                shape = (len(data), len(data[0]))
                data = [float(value) for row in data for value in row]
            else:
                shape = (len(data),)
                data = [float(value) for value in data]
        self.data = [float(value) for value in data]
        self.shape = tuple(shape)
        if _product(self.shape) != len(self.data):
            raise ValueError("Daten passen nicht zur Tensorform.")
        self.requires_grad = requires_grad
        self.grad = [0.0] * len(self.data) if requires_grad else None
        self.parents = tuple(parents)
        self._backward = backward or (lambda: None)

    @classmethod
    def zeros(cls, shape, requires_grad=False):
        return cls([0.0] * _product(shape), shape, requires_grad)

    @classmethod
    def random(cls, shape, scale=0.08, seed=None, requires_grad=False):
        generator = random.Random(seed)
        return cls([generator.uniform(-scale, scale) for _ in range(_product(shape))], shape, requires_grad)

    def _add_grad(self, values):
        if self.requires_grad:
            for index, value in enumerate(values):
                self.grad[index] += value

    def __add__(self, other):
        other = ensure_tensor(other)
        if self.shape != other.shape:
            raise ValueError("Addieren benötigt gleiche Tensorformen.")
        result = Tensor([a + b for a, b in zip(self.data, other.data)], self.shape, self.requires_grad or other.requires_grad, (self, other))
        def backward():
            if self.requires_grad:
                self._add_grad(result.grad)
            if other.requires_grad:
                other._add_grad(result.grad)
        result._backward = backward
        return result

    def __sub__(self, other):
        return self + (-ensure_tensor(other))

    def __neg__(self):
        result = Tensor([-value for value in self.data], self.shape, self.requires_grad, (self,))
        result._backward = lambda: self._add_grad([-value for value in result.grad])
        return result

    def __mul__(self, other):
        if isinstance(other, (int, float)):
            result = Tensor([value * other for value in self.data], self.shape, self.requires_grad, (self,))
            result._backward = lambda: self._add_grad([gradient * other for gradient in result.grad])
            return result
        other = ensure_tensor(other)
        if other.shape in ((), (1,)):
            scalar = other.data[0]
            result = Tensor([value * scalar for value in self.data], self.shape, self.requires_grad or other.requires_grad, (self, other))
            def backward():
                if self.requires_grad:
                    self._add_grad([gradient * scalar for gradient in result.grad])
                if other.requires_grad:
                    other._add_grad([sum(gradient * value for gradient, value in zip(result.grad, self.data))])
            result._backward = backward
            return result
        if self.shape != other.shape:
            raise ValueError("Multiplizieren benötigt gleiche Tensorformen.")
        result = Tensor([a * b for a, b in zip(self.data, other.data)], self.shape, self.requires_grad or other.requires_grad, (self, other))
        def backward():
            if self.requires_grad:
                self._add_grad([gradient * value for gradient, value in zip(result.grad, other.data)])
            if other.requires_grad:
                other._add_grad([gradient * value for gradient, value in zip(result.grad, self.data)])
        result._backward = backward
        return result

    def __rmul__(self, other):
        return self * other

    def __truediv__(self, other):
        return self * (1.0 / float(other))

    def matmul(self, other):
        other = ensure_tensor(other)
        if len(self.shape) != 2 or len(other.shape) != 2 or self.shape[1] != other.shape[0]:
            raise ValueError("Matmul benötigt kompatible 2D-Tensoren.")
        rows, inner, columns = self.shape[0], self.shape[1], other.shape[1]
        values = [sum(self.data[row * inner + k] * other.data[k * columns + column] for k in range(inner)) for row in range(rows) for column in range(columns)]
        result = Tensor(values, (rows, columns), self.requires_grad or other.requires_grad, (self, other))
        def backward():
            if self.requires_grad:
                self._add_grad([sum(result.grad[row * columns + column] * other.data[k * columns + column] for column in range(columns)) for row in range(rows) for k in range(inner)])
            if other.requires_grad:
                other._add_grad([sum(self.data[row * inner + k] * result.grad[row * columns + column] for row in range(rows)) for k in range(inner) for column in range(columns)])
        result._backward = backward
        return result

    def reshape(self, shape):
        if _product(shape) != len(self.data):
            raise ValueError("Reshape ändert die Elementanzahl.")
        result = Tensor(self.data[:], shape, self.requires_grad, (self,))
        result._backward = lambda: self._add_grad(result.grad)
        return result

    def transpose(self):
        if len(self.shape) != 2:
            raise ValueError("Transpose ist hier für 2D-Tensoren definiert.")
        rows, columns = self.shape
        result = Tensor([self.data[row * columns + column] for column in range(columns) for row in range(rows)], (columns, rows), self.requires_grad, (self,))
        result._backward = lambda: self._add_grad([result.grad[column * rows + row] for row in range(rows) for column in range(columns)])
        return result

    def row(self, index):
        if len(self.shape) != 2 or not 0 <= index < self.shape[0]:
            raise ValueError("Ungültiger Row-Index.")
        width = self.shape[1]
        result = Tensor(self.data[index * width:(index + 1) * width], (1, width), self.requires_grad, (self,))
        result._backward = lambda: self._add_grad(([0.0] * (index * width)) + result.grad + ([0.0] * ((self.shape[0] - index - 1) * width)))
        return result

    def select(self, index):
        if not 0 <= index < len(self.data):
            raise ValueError("Ungültiger Tensor-Index.")
        result = Tensor([self.data[index]], (), self.requires_grad, (self,))
        result._backward = lambda: self._add_grad([result.grad[0] if position == index else 0.0 for position in range(len(self.data))])
        return result

    def gather(self, indices):
        """Wählt aus einem 2D-Tensor pro Zeile genau einen Wert aus (z. B. die Zielwahrscheinlichkeit je Sequenzposition)."""
        if len(self.shape) != 2:
            raise ValueError("gather benötigt einen 2D-Tensor.")
        rows, columns = self.shape
        if len(indices) != rows:
            raise ValueError("gather benötigt für jede Zeile genau einen Index.")
        values = [self.data[row * columns + indices[row]] for row in range(rows)]
        result = Tensor(values, (rows,), self.requires_grad, (self,))
        def backward():
            gradients = [0.0] * len(self.data)
            for row in range(rows):
                gradients[row * columns + indices[row]] = result.grad[row]
            self._add_grad(gradients)
        result._backward = backward
        return result

    def sum(self):
        result = Tensor([sum(self.data)], (), self.requires_grad, (self,))
        result._backward = lambda: self._add_grad([result.grad[0]] * len(self.data))
        return result

    def mean(self):
        return self.sum() / len(self.data)

    def map(self, function, derivative):
        result = Tensor([function(value) for value in self.data], self.shape, self.requires_grad, (self,))
        result._backward = lambda: self._add_grad([gradient * derivative(value) for gradient, value in zip(result.grad, self.data)])
        return result

    def relu(self):
        return self.map(lambda value: max(0.0, value), lambda value: 1.0 if value > 0 else 0.0)

    def tanh(self):
        return self.map(math.tanh, lambda value: 1.0 - math.tanh(value) ** 2)

    def sigmoid(self):
        def sigmoid(value):
            return 1.0 / (1.0 + math.exp(-max(-60.0, min(60.0, value))))
        return self.map(sigmoid, lambda value: sigmoid(value) * (1.0 - sigmoid(value)))

    def log(self):
        def safe_log(value):
            return math.log(max(value, 1e-12))
        def derivative(value):
            return 1.0 / max(value, 1e-12)
        return self.map(safe_log, derivative)

    def backward(self):
        if self.shape not in ((), (1,)):
            raise ValueError("backward() erwartet einen skalaren Tensor.")
        order, visited = [], set()
        def visit(node):
            if id(node) in visited:
                return
            visited.add(id(node))
            for parent in node.parents:
                visit(parent)
            order.append(node)
        visit(self)
        for node in order:
            if node.grad is None:
                node.grad = [0.0] * len(node.data)
        self.grad[0] = 1.0
        for node in reversed(order):
            node._backward()


def ensure_tensor(value):
    return value if isinstance(value, Tensor) else Tensor(value)


def row_softmax(inputs):
    if len(inputs.shape) != 2:
        raise ValueError("row_softmax benötigt einen 2D-Tensor.")
    rows, columns = inputs.shape
    probabilities = []
    for row in range(rows):
        values = inputs.data[row * columns:(row + 1) * columns]
        peak = max(values)
        exponentials = [math.exp(value - peak) for value in values]
        total = sum(exponentials)
        probabilities.extend(value / total for value in exponentials)
    result = Tensor(probabilities, inputs.shape, inputs.requires_grad, (inputs,))
    def backward():
        gradients = [0.0] * len(inputs.data)
        for row in range(rows):
            start = row * columns
            for index in range(columns):
                probability = result.data[start + index]
                gradients[start + index] = probability * sum(
                    result.grad[start + other] * ((1.0 if index == other else 0.0) - probabilities[start + other])
                    for other in range(columns)
                )
        inputs._add_grad(gradients)
    result._backward = backward
    return result


def stack_rows(rows):
    if not rows or any(row.shape[0] != 1 for row in rows):
        raise ValueError("stack_rows benötigt nichtleere 1xN-Tensoren.")
    width = rows[0].shape[1]
    if any(row.shape[1] != width for row in rows):
        raise ValueError("Alle Rows müssen dieselbe Breite haben.")
    result = Tensor([value for row in rows for value in row.data], (len(rows), width), any(row.requires_grad for row in rows), tuple(rows))
    def backward():
        for index, row in enumerate(rows):
            row._add_grad(result.grad[index * width:(index + 1) * width])
    result._backward = backward
    return result


def concat_columns(tensors):
    if not tensors or any(len(tensor.shape) != 2 for tensor in tensors):
        raise ValueError("concat_columns benötigt 2D-Tensoren.")
    rows = tensors[0].shape[0]
    if any(tensor.shape[0] != rows for tensor in tensors):
        raise ValueError("Alle Tensoren müssen gleich viele Zeilen haben.")
    widths = [tensor.shape[1] for tensor in tensors]
    values = []
    for row in range(rows):
        for tensor, width in zip(tensors, widths):
            values.extend(tensor.data[row * width:(row + 1) * width])
    result = Tensor(values, (rows, sum(widths)), any(tensor.requires_grad for tensor in tensors), tuple(tensors))
    def backward():
        for row in range(rows):
            offset = row * sum(widths)
            cursor = 0
            for tensor, width in zip(tensors, widths):
                tensor._add_grad(result.grad[offset + cursor:offset + cursor + width])
                cursor += width
    result._backward = backward
    return result


def causal_mask(size):
    """Additive Maske (0 erlaubt, sehr negativ verboten) für Selbst-Attention, die nicht in die Zukunft schauen darf."""
    return Tensor([0.0 if column <= row else -1e9 for row in range(size) for column in range(size)], (size, size))


class Module:
    def parameters(self):
        return []

    def __call__(self, inputs):
        return self.forward(inputs)


class Activation(Module):
    def __init__(self, name):
        activations = {"relu": Tensor.relu, "sigmoid": Tensor.sigmoid, "tanh": Tensor.tanh}
        if name not in activations:
            raise ValueError(f"Unbekannte Aktivierung: {name}")
        self.activation = activations[name]

    def forward(self, inputs):
        return self.activation(inputs)


class Linear(Module):
    def __init__(self, input_size, output_size, seed=None):
        self.weight = Tensor.random((input_size, output_size), scale=1.0 / math.sqrt(input_size), seed=seed, requires_grad=True)
        self.bias = Tensor.zeros((1, output_size), requires_grad=True)

    def forward(self, inputs):
        rows = inputs.shape[0]
        bias = Tensor(self.bias.data * rows, (rows, self.bias.shape[1]), self.bias.requires_grad, (self.bias,))
        bias._backward = lambda: self.bias._add_grad([sum(bias.grad[row * self.bias.shape[1] + column] for row in range(rows)) for column in range(self.bias.shape[1])])
        return inputs.matmul(self.weight) + bias

    def parameters(self):
        return [self.weight, self.bias]


class Sequential(Module):
    def __init__(self, *layers):
        self.layers = layers

    def forward(self, inputs):
        for layer in self.layers:
            inputs = layer(inputs)
        return inputs

    def parameters(self):
        return [parameter for layer in self.layers for parameter in layer.parameters()]


class Adam:
    def __init__(self, parameters, learning_rate=0.01, beta1=0.9, beta2=0.999, epsilon=1e-8):
        self.parameters = list(parameters)
        self.learning_rate, self.beta1, self.beta2, self.epsilon = learning_rate, beta1, beta2, epsilon
        self.m = [[0.0] * len(parameter.data) for parameter in self.parameters]
        self.v = [[0.0] * len(parameter.data) for parameter in self.parameters]
        self.step_number = 0

    def zero_grad(self):
        for parameter in self.parameters:
            parameter.grad = [0.0] * len(parameter.data)

    def step(self):
        self.step_number += 1
        for parameter, first, second in zip(self.parameters, self.m, self.v):
            for index, gradient in enumerate(parameter.grad):
                first[index] = self.beta1 * first[index] + (1 - self.beta1) * gradient
                second[index] = self.beta2 * second[index] + (1 - self.beta2) * gradient * gradient
                correction_first = first[index] / (1 - self.beta1 ** self.step_number)
                correction_second = second[index] / (1 - self.beta2 ** self.step_number)
                parameter.data[index] -= self.learning_rate * correction_first / (math.sqrt(correction_second) + self.epsilon)

    def state_dict(self):
        return {
            "learning_rate": self.learning_rate,
            "beta1": self.beta1,
            "beta2": self.beta2,
            "epsilon": self.epsilon,
            "step_number": self.step_number,
            "m": self.m,
            "v": self.v,
        }

    def load_state_dict(self, state):
        if len(state.get("m", [])) != len(self.parameters) or len(state.get("v", [])) != len(self.parameters):
            raise ValueError("Optimizer-Checkpoint passt nicht zur Modellstruktur.")
        for saved, parameter in zip(state["m"], self.parameters):
            if len(saved) != len(parameter.data):
                raise ValueError("Optimizer-Checkpoint hat eine falsche Tensorgröße.")
        for saved, parameter in zip(state["v"], self.parameters):
            if len(saved) != len(parameter.data):
                raise ValueError("Optimizer-Checkpoint hat eine falsche Tensorgröße.")
        self.learning_rate = state["learning_rate"]
        self.beta1 = state["beta1"]
        self.beta2 = state["beta2"]
        self.epsilon = state["epsilon"]
        self.step_number = int(state["step_number"])
        self.m = state["m"]
        self.v = state["v"]


class Trainer:
    def __init__(self, model, optimizer):
        self.model, self.optimizer = model, optimizer

    def train_batch(self, inputs, targets):
        self.optimizer.zero_grad()
        predictions = self.model(Tensor(inputs))
        target = Tensor(targets, predictions.shape)
        loss = ((predictions - target) * (predictions - target)).mean()
        loss.backward()
        self.optimizer.step()
        return loss.data[0]


class ByteTokenizer:
    def encode(self, text):
        return list(text.encode("utf-8"))

    def decode(self, tokens):
        return bytes(max(0, min(255, int(token))) for token in tokens).decode("utf-8", errors="replace")


class TextEncoder:
    def __init__(self, width=16):
        self.width = width
        self.tokenizer = ByteTokenizer()

    def encode(self, text):
        tokens = self.tokenizer.encode(text)
        return [[(token / 255.0) if column == 0 else 0.0 for column in range(self.width)] for token in tokens]


class ByteEncoder:
    def __init__(self, width=16):
        self.width = width

    def encode(self, content):
        if isinstance(content, str):
            content = content.encode("utf-8")
        return [[(value / 255.0) if column == 0 else 0.0 for column in range(self.width)] for value in content]


class AudioEncoder:
    def __init__(self, width=16):
        self.width = width

    def encode_wav(self, path):
        with wave.open(str(path), "rb") as audio:
            channels = audio.getnchannels()
            sample_width = audio.getsampwidth()
            frame_count = audio.getnframes()
            raw = audio.readframes(frame_count)
        if sample_width not in {1, 2, 4}:
            raise ValueError("Nur 8-, 16- und 32-Bit-PCM-WAV werden unterstützt.")
        format_code = {1: "B", 2: "h", 4: "i"}[sample_width]
        samples = struct.unpack("<" + format_code * (len(raw) // sample_width), raw)
        frames = []
        for index in range(0, len(samples), channels):
            frame = sum(samples[index:index + channels]) / max(channels, 1)
            scale = 127.0 if sample_width == 1 else float(2 ** (sample_width * 8 - 1))
            frames.append(max(-1.0, min(1.0, frame / scale)))
        return [[sample if column == 0 else 0.0 for column in range(self.width)] for sample in frames]


class ImageEncoder:
    def __init__(self, width=16, size=(16, 16)):
        self.width = width
        self.size = size

    def encode(self, path):
        try:
            from PIL import Image
        except ImportError as error:
            raise RuntimeError("ImageEncoder benötigt Pillow.") from error
        with Image.open(path).convert("L") as image:
            image = image.resize(self.size)
            return [[(pixel / 255.0) if column == 0 else 0.0 for column in range(self.width)] for pixel in image.getdata()]


class PositionalEncoding:
    def __init__(self, width):
        self.width = width

    def apply(self, inputs):
        values = inputs.data[:]
        for position in range(inputs.shape[0]):
            for index in range(inputs.shape[1]):
                angle = position / (10000 ** (2 * (index // 2) / self.width))
                values[position * self.width + index] += math.sin(angle) if index % 2 == 0 else math.cos(angle)
        result = Tensor(values, inputs.shape, inputs.requires_grad, (inputs,))
        result._backward = lambda: inputs._add_grad(result.grad)
        return result


class SelfAttention(Module):
    def __init__(self, width, seed=None, causal=False):
        self.query, self.key, self.value = Linear(width, width, seed), Linear(width, width, seed), Linear(width, width, seed)
        self.scale = math.sqrt(width)
        self.causal = causal

    def forward(self, inputs):
        queries, keys, values = self.query(inputs), self.key(inputs), self.value(inputs)
        scores = queries.matmul(keys.transpose()) / self.scale
        if self.causal:
            scores = scores + causal_mask(scores.shape[0])
        return row_softmax(scores).matmul(values)

    def parameters(self):
        return self.query.parameters() + self.key.parameters() + self.value.parameters()


class MultiHeadAttention(Module):
    def __init__(self, width, head_count=2, seed=None, causal=False):
        if width % head_count:
            raise ValueError("width muss durch head_count teilbar sein.")
        head_width = width // head_count
        self.projections = [Linear(width, head_width, None if seed is None else seed + index) for index in range(head_count)]
        self.heads = [SelfAttention(head_width, None if seed is None else seed + head_count + index, causal=causal) for index in range(head_count)]
        self.output = Linear(width, width, None if seed is None else seed + 2 * head_count)

    def forward(self, inputs):
        heads = [attention(projection(inputs)) for projection, attention in zip(self.projections, self.heads)]
        return self.output(concat_columns(heads))

    def parameters(self):
        return [parameter for projection in self.projections for parameter in projection.parameters()] + [parameter for head in self.heads for parameter in head.parameters()] + self.output.parameters()


class TransformerBlock(Module):
    def __init__(self, width, hidden_width=None, seed=None, causal=False):
        hidden_width = hidden_width or width * 2
        self.position = PositionalEncoding(width)
        self.attention = MultiHeadAttention(width, head_count=2 if width % 2 == 0 else 1, seed=seed, causal=causal)
        self.feed_forward = Sequential(
            Linear(width, hidden_width, None if seed is None else seed + 10),
            Activation("relu"),
            Linear(hidden_width, width, None if seed is None else seed + 11),
        )

    def forward(self, inputs):
        encoded = self.position.apply(inputs)
        attended = encoded + self.attention(encoded)
        return attended + self.feed_forward(attended)

    def parameters(self):
        return self.attention.parameters() + self.feed_forward.parameters()


class MixtureOfExperts(Module):
    def __init__(self, input_size, output_size, expert_count=2, seed=None):
        self.experts = [Linear(input_size, output_size, None if seed is None else seed + index) for index in range(expert_count)]
        self.router = Linear(input_size, expert_count, seed)

    def forward(self, inputs):
        scores = self.router(inputs)
        routing = row_softmax(scores)
        expert_outputs = [expert(inputs) for expert in self.experts]
        rows = []
        for row in range(inputs.shape[0]):
            combined = expert_outputs[0].row(row) * routing.row(row).select(0)
            for expert in range(1, len(self.experts)):
                combined = combined + expert_outputs[expert].row(row) * routing.row(row).select(expert)
            rows.append(combined)
        return stack_rows(rows)

    def parameters(self):
        return self.router.parameters() + [parameter for expert in self.experts for parameter in expert.parameters()]


class SyntheticData:
    @staticmethod
    def xor(repeats=16):
        inputs = [[0.0, 0.0], [0.0, 1.0], [1.0, 0.0], [1.0, 1.0]] * repeats
        targets = [[0.0], [1.0], [1.0], [0.0]] * repeats
        return inputs, targets

    @staticmethod
    def arithmetic(count=100, seed=7):
        generator = random.Random(seed)
        inputs, targets = [], []
        for _ in range(count):
            first, second = generator.randrange(10), generator.randrange(10)
            inputs.append([first / 9.0, second / 9.0])
            targets.append([(first + second) / 18.0])
        return inputs, targets

    @staticmethod
    def logic_puzzles(count=100, seed=7):
        generator = random.Random(seed)
        examples = []
        for _ in range(count):
            first, second = generator.randrange(2), generator.randrange(2)
            examples.append({"question": f"Wenn A={first} und B={second}, ist A UND B?", "answer": first and second})
        return examples

    @staticmethod
    def grammar(count=100, seed=7):
        generator = random.Random(seed)
        subjects = ("Die Katze", "Der Hund", "Das Kind")
        verbs = ("schlaeft", "rennt", "lernt")
        objects = ("im Haus", "im Park", "in der Schule")
        return [f"{generator.choice(subjects)} {generator.choice(verbs)} {generator.choice(objects)}." for _ in range(count)]


class Curriculum:
    def __init__(self, stages):
        self.stages = list(stages)
        self.index = 0

    @property
    def current(self):
        return self.stages[self.index]

    def advance(self, score, threshold=0.8):
        if score >= threshold and self.index < len(self.stages) - 1:
            self.index += 1
        return self.current


class GridWorld:
    def __init__(self, width=4, height=4):
        self.width, self.height = width, height
        self.goal = (width - 1, height - 1)
        self.reset()

    def reset(self):
        self.position = (0, 0)
        return self.position

    def step(self, action):
        x, y = self.position
        moves = ((0, -1), (0, 1), (-1, 0), (1, 0))
        dx, dy = moves[action]
        self.position = (max(0, min(self.width - 1, x + dx)), max(0, min(self.height - 1, y + dy)))
        done = self.position == self.goal
        return self.position, (1.0 if done else -0.01), done


class QAgent:
    def __init__(self, action_count=4, learning_rate=0.2, discount=0.95, seed=7):
        self.action_count = action_count
        self.learning_rate, self.discount = learning_rate, discount
        self.values = {}
        self.random = random.Random(seed)

    def choose(self, state, exploration=0.1):
        if self.random.random() < exploration:
            return self.random.randrange(self.action_count)
        return max(range(self.action_count), key=lambda action: self.values.get((state, action), 0.0))

    def learn(self, state, action, reward, next_state, done):
        old = self.values.get((state, action), 0.0)
        future = 0.0 if done else max(self.values.get((next_state, choice), 0.0) for choice in range(self.action_count))
        self.values[(state, action)] = old + self.learning_rate * (reward + self.discount * future - old)

    def train(self, environment, episodes=100, max_steps=100, exploration=0.1):
        rewards = []
        for _ in range(episodes):
            state = environment.reset()
            total = 0.0
            for _ in range(max_steps):
                action = self.choose(state, exploration)
                next_state, reward, done = environment.step(action)
                self.learn(state, action, reward, next_state, done)
                state, total = next_state, total + reward
                if done:
                    break
            rewards.append(total)
        return rewards


class _TextExtractor(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.ignored_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.ignored_depth += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.ignored_depth:
            self.ignored_depth -= 1

    def handle_data(self, data):
        if not self.ignored_depth and data.strip():
            self.parts.append(" ".join(data.split()))


class LiveInput:
    @staticmethod
    def fetch_text(url, timeout=10, encoding="utf-8"):
        with urlopen(url, timeout=timeout) as response:
            return response.read().decode(encoding, errors="replace")

    @staticmethod
    def fetch_web_text(url, timeout=10, encoding="utf-8"):
        parser = _TextExtractor()
        parser.feed(LiveInput.fetch_text(url, timeout, encoding))
        return " ".join(parser.parts)


class Checkpoint:
    @staticmethod
    def save(path, model):
        payload = [{"shape": parameter.shape, "data": parameter.data} for parameter in model.parameters()]
        Path(path).write_text(json.dumps(payload), encoding="utf-8")

    @staticmethod
    def load(path, model):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        parameters = model.parameters()
        if len(payload) != len(parameters):
            raise ValueError("Checkpoint passt nicht zur Modellstruktur.")
        for saved, parameter in zip(payload, parameters):
            if tuple(saved["shape"]) != parameter.shape:
                raise ValueError("Checkpoint-Tensor hat die falsche Form.")
            parameter.data = saved["data"]


class ModelArchive:
    @staticmethod
    def save(path, model, metadata=None):
        payload = {
            "format": "ki-engine-model-v1",
            "metadata": metadata or {},
            "parameters": [{"shape": parameter.shape, "data": parameter.data} for parameter in model.parameters()],
        }
        Path(path).write_text(json.dumps(payload), encoding="utf-8")

    @staticmethod
    def load(path, model):
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if payload.get("format") != "ki-engine-model-v1":
            raise ValueError("Unbekanntes Modellarchivformat.")
        parameters = model.parameters()
        saved_parameters = payload.get("parameters", [])
        if len(saved_parameters) != len(parameters):
            raise ValueError("Modellarchiv passt nicht zur Modellstruktur.")
        for saved, parameter in zip(saved_parameters, parameters):
            if tuple(saved["shape"]) != parameter.shape:
                raise ValueError("Modellarchiv enthält eine falsche Tensorform.")
            parameter.data = saved["data"]
        return payload.get("metadata", {})


class TrainingPipeline:
    def __init__(self, model, checkpoint_path=None, curriculum=None, curriculum_data=None, learning_rate=0.01):
        self.model = model
        self.optimizer = Adam(model.parameters(), learning_rate=learning_rate)
        self.curriculum = curriculum
        self.curriculum_data = curriculum_data
        self.checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
        self.epoch = 0
        self.history = []
        self.validation_history = []

    @property
    def memory_path(self):
        return self.checkpoint_path.with_suffix(".state.json") if self.checkpoint_path else None

    def load(self):
        if not self.checkpoint_path or not self.checkpoint_path.is_file():
            return False
        Checkpoint.load(self.checkpoint_path, self.model)
        if self.memory_path and self.memory_path.is_file():
            state = json.loads(self.memory_path.read_text(encoding="utf-8"))
            self.epoch = int(state.get("epoch", 0))
            self.history = list(state.get("losses", []))
            self.validation_history = list(state.get("validation_losses", []))
            if "optimizer" in state:
                self.optimizer.load_state_dict(state["optimizer"])
            if self.curriculum:
                self.curriculum.index = min(int(state.get("curriculum_index", 0)), len(self.curriculum.stages) - 1)
        return True

    def save(self):
        if not self.checkpoint_path:
            return
        self.checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
        Checkpoint.save(self.checkpoint_path, self.model)
        state = {
            "epoch": self.epoch,
            "losses": self.history,
            "validation_losses": self.validation_history,
            "curriculum_index": self.curriculum.index if self.curriculum else 0,
            "optimizer": self.optimizer.state_dict(),
        }
        self.memory_path.write_text(json.dumps(state), encoding="utf-8")

    def train(self, inputs, targets, epochs=1, batch_size=None, validation_data=None):
        trainer = Trainer(self.model, self.optimizer)
        losses = []
        for _ in range(epochs):
            current_inputs, current_targets = inputs, targets
            if self.curriculum_data and self.curriculum:
                current_inputs, current_targets = self.curriculum_data[self.curriculum.index]
            batch_size = batch_size or len(current_inputs)
            epoch_losses = []
            for start in range(0, len(current_inputs), batch_size):
                epoch_losses.append(trainer.train_batch(
                    current_inputs[start:start + batch_size],
                    current_targets[start:start + batch_size],
                ))
            loss = sum(epoch_losses) / len(epoch_losses)
            self.epoch += 1
            self.history.append(loss)
            losses.append(loss)
            if validation_data:
                self.validation_history.append(self.validation_loss(*validation_data))
            if self.curriculum:
                self.curriculum.advance(1.0 / (1.0 + loss))
            self.save()
        return losses

    def validation_loss(self, inputs, targets):
        predictions = self.model(Tensor(inputs))
        expected = Tensor(targets, predictions.shape)
        difference = predictions - expected
        return ((difference * difference).mean()).data[0]


class Runtime:
    def __init__(self, model):
        self.model = model

    def predict(self, inputs):
        return self.model(Tensor(inputs)).data

    def infer(self, inputs):
        return self.predict(inputs)

    def infer_batch(self, batches):
        return [self.infer(inputs) for inputs in batches]

    def train(self, inputs, targets, epochs=100):
        optimizer = Adam(self.model.parameters())
        trainer = Trainer(self.model, optimizer)
        return [trainer.train_batch(inputs, targets) for _ in range(epochs)]


if __name__ == "__main__":
    inputs, targets = SyntheticData.xor()
    model = Sequential(Linear(2, 4, seed=1), Linear(4, 1, seed=2))
    losses = Runtime(model).train(inputs, targets, epochs=200)
    print(f"Startverlust: {losses[0]:.4f}; Endverlust: {losses[-1]:.4f}")
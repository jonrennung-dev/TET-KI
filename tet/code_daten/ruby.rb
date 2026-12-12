def begruessung(name)
  "Hallo, #{name}!"
end

class Zaehler
  attr_reader :wert
  def initialize(start = 0)
    @wert = start
  end
  def erhoehen(schritt = 1)
    @wert += schritt
  end
end

p [1, 2, 3, 4].select(&:even?)
